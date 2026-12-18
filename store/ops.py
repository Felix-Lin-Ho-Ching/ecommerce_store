"""Private SQLite maintenance and safe process-level diagnostics."""

import argparse
import json
import logging
import os
import re
import sqlite3
import threading
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from auth import token

from . import mail, vault
from .common import valid

PUBLIC = Path(__file__).resolve().parents[1] / "public"


class Log(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "event": record.getMessage(),
                "component": record.name,
            }
        )


def configure(demo, base):
    if os.getenv("DEMO_MODE", "1") not in ("0", "1"):
        raise SystemExit("Select DEMO_MODE 0 or 1 explicitly")
    parsed = urlsplit(base)
    if base and (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.path
        or parsed.query
        or parsed.fragment
        or not re.fullmatch(r"https?://[A-Za-z0-9.:\[\]-]+", base)
    ):
        raise SystemExit("PUBLIC_URL must be a single origin")
    if demo:
        return
    if not (
        base.startswith("https://")
        and os.getenv("DATABASE_PATH")
        and os.getenv("BACKUP_DIR")
        and (
            os.getenv("PAYMENT_GATEWAY") == "authorize"
            or os.getenv("STRIPE_WEBHOOK_SECRET", "").startswith("whsec_")
        )
        and len(os.getenv("ACCOUNT_SECRET", "")) >= 32
        and mail.configured()
    ):
        raise SystemExit("Missing deployment configuration. See docs/DEPLOYMENT.md")
    if (
        not os.getenv("MAIL_PORT", "465").isdigit()
        or not 1 <= int(os.getenv("MAIL_PORT", "465")) <= 65535
    ):
        raise SystemExit("Invalid SMTP port.")
    if Path(os.environ["BACKUP_DIR"]).resolve().is_relative_to(PUBLIC.resolve()):
        raise SystemExit("Backups must be private.")
    if os.getenv("OFFSITE_BACKUP_DIR"):
        try:
            vault.key()
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    accounts = [
        (os.getenv(role + "_EMAIL", ""), os.getenv(role + "_PASSWORD", ""))
        for role in ("ADMIN", "DRIVER")
    ]
    accounts += list(json.loads(os.getenv("DRIVER_ACCOUNTS_JSON", "{}")).items())
    if any(
        not valid(address) or len(password) < 14 for address, password in accounts
    ) or len({e.lower() for e, p in accounts}) != len(accounts):
        raise SystemExit("Configure distinct staff accounts with long passwords.")


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.window = 0
        self.clients: dict[str, int] = {}
        self.count = self.errors = self.blocked = 0
        self.edge: dict[str, list[float]] = {}
        self.start = time.monotonic()

    def login_allowed(self, client):
        with self.lock:
            now = time.monotonic()
            recent = [t for t in self.edge.get(client, []) if t > now - 60]
            if len(recent) >= 20:
                self.blocked += 1
                return False
            recent.append(now)
            if len(self.edge) >= 20000:
                self.edge = {k: v for k, v in self.edge.items() if v[-1] > now - 60}
                if len(self.edge) >= 20000 and client not in self.edge:
                    return False
            self.edge[client] = recent
            return True

    def admit(self, client):
        with self.lock:
            minute = int(time.monotonic() // 60)
            if self.window != minute:
                self.clients.clear()
                self.window = minute
            self.count += 1
            self.clients[client] = self.clients.get(client, 0) + 1
            if self.clients[client] > 600:
                self.blocked += 1
                return False
            return True

    def stats(self, db):
        return {
            "requests": self.count,
            "errors": self.errors,
            "limited": self.blocked,
            "uptime": int(time.monotonic() - self.start),
            "backup": dict(
                db.execute("SELECT backup,failed FROM maintenance").fetchone()
            ),
            "mail": dict(
                db.execute("SELECT status,count(*) FROM outbox GROUP BY status")
            ),
            "unlinked_checkouts": db.execute(
                """SELECT count(*) FROM orders WHERE payment='pending' AND (session IS NULL OR session LIKE 'anet_%')
                   AND EXISTS(SELECT 1 FROM payment_environment WHERE mode<>'mock')"""
            ).fetchone()[0],
            "oldest_pending_seconds": db.execute(
                """SELECT coalesce(max(unixepoch()-unixepoch(created)),0)
                   FROM orders WHERE payment='pending'"""
            ).fetchone()[0],
            "paid_cancellations": db.execute(
                "SELECT count(*) FROM orders WHERE payment='paid' AND state IN ('cancelled','unfulfillable')"
            ).fetchone()[0],
            "failed_refunds": db.execute(
                "SELECT count(*) FROM refund_exceptions WHERE resolved IS NULL"
            ).fetchone()[0],
            "payment_holds": db.execute(
                "SELECT count(*) FROM payment_reviews WHERE status<>'approved'"
            ).fetchone()[0],
        }


def checked(db, mode):
    if db.execute("SELECT mode FROM instance_mode WHERE id=1").fetchone()[0] != mode:
        raise ValueError("Database mode mismatch")
    if (
        db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Snapshot consistency check failed")


def copy_database(source, destination, mode, recovery=False):
    source = Path(source).resolve()
    destination = Path(destination)
    if destination.is_symlink() or any(
        p.resolve().is_relative_to(PUBLIC.resolve()) for p in (source, destination)
    ):
        raise ValueError("Use private storage outside public")
    destination = destination.resolve()

    def available():
        if any(
            os.path.lexists(str(destination) + suffix)
            for suffix in ("", "-wal", "-shm", "-journal")
        ):
            raise ValueError("Use a new destination")

    available()
    if recovery and (
        mode != "live"
        or any(
            os.path.lexists(str(source) + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        )
    ):
        raise ValueError("Choose a closed live snapshot")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp) / "snapshot"
        url = source.as_uri() + "?mode=ro" + ("&immutable=1" if recovery else "")
        with (
            closing(sqlite3.connect(url, uri=True)) as db,
            closing(sqlite3.connect(staging)) as copy,
        ):
            db.backup(copy, pages=256)
            copy.execute("PRAGMA journal_mode=DELETE")
            checked(copy, mode)
            if recovery:
                if copy.execute(
                    "SELECT 1 FROM sqlite_schema WHERE type='trigger'"
                ).fetchone():
                    raise ValueError("Unexpected triggers")
                copy.execute("PRAGMA secure_delete=ON")
                copy.create_function("rotate_link", 0, token)
                with copy:
                    for table in (
                        "sessions",
                        "challenges",
                        "signup_invites",
                        "bootstrap",
                        "consent",
                        "subscriptions",
                    ):
                        copy.execute(f"DELETE FROM {table}")
                    copy.execute(
                        "INSERT OR IGNORE INTO recovered_customers SELECT id FROM users WHERE role='customer'"
                    )
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='cms_recovery'"
                    ).fetchone():
                        copy.execute("DELETE FROM cms_recovery")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='cms_schedule'"
                    ).fetchone():
                        copy.execute("""UPDATE cms_schedule SET status='Cancelled',detail='Cancelled during restore'
                                     WHERE status='Pending'""")
                    copy.execute("UPDATE users SET salt=NULL,hash=NULL")
                    copy.execute("UPDATE orders SET tracking=rotate_link()")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name='mcf_jobs'"
                    ).fetchone():
                        # Keep evidence but require explicit reconciliation before another provider call.
                        copy.execute("""UPDATE mcf_jobs SET due=NULL,lease=NULL,until_time=NULL,
                                        error='recovery_review'""")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name='guest_receipts'"
                    ).fetchone():
                        copy.execute("DELETE FROM guest_receipts")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name='basket_reviews'"
                    ).fetchone():
                        copy.execute("DELETE FROM basket_reviews")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name='baskets'"
                    ).fetchone():
                        for table in (
                            "baskets",
                            "basket_orders",
                            "releases",
                            "reminders",
                            "watches",
                            "shipment_quotes",
                            "automation",
                            "permission_sets",
                            "gift_codes",
                        ):
                            copy.execute(f"DELETE FROM {table}")
                    if copy.execute(
                        "SELECT 1 FROM sqlite_schema WHERE name='checkout_recovery'"
                    ).fetchone():
                        # Old idempotency keys point to retired tracking links.
                        copy.execute("UPDATE checkout_recovery SET started=0")
                    copy.execute(
                        "UPDATE outbox SET status='suppressed' WHERE status IN ('queued','sending','failed')"
                    )
                copy.execute("VACUUM")
                checked(copy, mode)
        staging.chmod(0o600)
        available()
        os.link(staging, destination)


def backup(path, folder, mode):
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    dest = Path(folder) / f"foamfield-{mode}-{stamp}.sqlite3"
    copy_database(path, dest, mode)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE maintenance SET backup=CURRENT_TIMESTAMP,failed=0")
    return dest


def secure_copy(source, folder):
    return vault.seal(source, folder)


def run(connect, path, stop):
    while not stop.is_set():
        interval = 86400
        try:
            primary = backup(path, os.environ["BACKUP_DIR"], "live")
            if os.getenv("OFFSITE_BACKUP_DIR"):
                vault = Path(os.environ["OFFSITE_BACKUP_DIR"]).resolve()
                if (
                    not vault.is_dir()
                    or vault == primary.parent.resolve()
                    or vault.is_relative_to(PUBLIC.resolve())
                ):
                    raise ValueError(
                        "A separate, mounted private backup directory is required."
                    )
                secure_copy(primary, vault)
                with closing(connect()) as db, db:
                    db.execute(
                        "INSERT OR REPLACE INTO automation VALUES('Offsite backup',unixepoch(),'Copied and checked')"
                    )
        except (OSError, sqlite3.Error, ValueError):
            logging.getLogger(__name__).error("Backup failed")
            interval = 300
            try:
                with closing(connect()) as db, db:
                    db.execute("UPDATE maintenance SET failed=1")
            except sqlite3.Error:
                logging.getLogger(__name__).error("Maintenance status unavailable")
        stop.wait(interval)


def main():
    vault.provision()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if os.getenv("DEMO_MODE") != "0":
        parser.error("For synthetic databases use checks.demo_restore")
    try:
        if args.action == "restore" and args.source.suffix == ".enc":
            if args.destination.resolve().is_relative_to(PUBLIC.resolve()):
                raise ValueError("Private storage required")
            with TemporaryDirectory(dir=args.destination.parent) as folder:
                source = Path(folder) / "snapshot.sqlite3"
                vault.unseal(args.source, source)
                copy_database(source, args.destination, "live", True)
        else:
            copy_database(
                args.source, args.destination, "live", args.action == "restore"
            )
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise SystemExit(
            "Maintenance failed. Check mode, storage and integrity."
        ) from exc
    print("Database verified. Review provider activity before restarting workers.")


if __name__ == "__main__":
    main()
