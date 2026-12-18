"""Server-side product approval, checkout, durable work and dispatcher controls."""

import json
import logging
import random
import re
import secrets
import smtplib
import ssl
import time
from contextlib import closing
from dataclasses import asdict
from email.message import EmailMessage

import cms

from .config import CATEGORIES, RESTRICTED, TOY_NAMES, Config, digest
from .contracts import MALFORMED, address, order_body, shipment_state, shipping
from .mock import Mock
from .spapi import Amazon, Problem


def now():
    return int(time.time())


def candidate(db, variant):
    row = db.execute(
        """SELECT p.id AS product,p.name,p.category,p.series,p.feature,p.description,
                        p.image,v.id AS variant,v.label,v.sku
                        FROM variants v JOIN products p ON p.id=v.product_id
                        WHERE v.id=? AND p.active=1 AND v.active=1""",
        (variant,),
    ).fetchone()
    if (
        not row
        or row["category"] not in CATEGORIES
        or not re.search(TOY_NAMES[row["category"]], row["name"], re.IGNORECASE)
        or not re.fullmatch(r"(?:toy|item)-[a-f0-9]{20}", row["product"])
        or RESTRICTED.search(" ".join(str(v) for v in row))
    ):
        raise Problem("ineligible")
    return dict(row)


def schedule(db, scope, kind, target, delay=0):
    db.execute(
        """INSERT INTO mcf_jobs(scope,kind,target,due) VALUES (?,?,?,?)
                  ON CONFLICT(scope,kind,target) DO UPDATE SET due=excluded.due,attempts=0,error=NULL""",
        (scope, kind, target, now() + delay),
    )


def note(db, scope, target, event):
    db.execute("INSERT INTO mcf_log(scope,target,event) VALUES (?,?,?)", (scope, target, event))


def delivery(order,country="AU"):
    parts = order["address"].rsplit(", ", 2)
    if len(parts) != 3:
        raise Problem("address")
    return address(
        {
            "name": order["name"],
            "street": parts[0],
            "suburb": parts[1],
            "state": parts[2],
            "postcode": order["postcode"],
        }, country
    )


class Service:
    def __init__(self, cfg: Config, connect):
        self.cfg = cfg
        self.connect = connect
        self.scope = cfg.scope
        self._provider = None if cfg.mode == "disabled" else Mock(connect) if cfg.mode == "mock" else Amazon(cfg)
        self.interval = 15 if cfg.mode == "mock" else 300

    @property
    def api(self) -> Mock | Amazon:
        if self._provider is None:
            raise Problem("disabled")
        return self._provider

    def mapping(self, db, variant, enabled=True):
        if self._provider is None:
            raise Problem("disabled")
        permit = self.cfg.approvals.get(variant)
        if not permit:
            raise Problem("ineligible")
        item = candidate(db, variant)
        if item["category"] != permit.category or digest(item) != permit.fingerprint:
            raise Problem("ineligible")
        row = db.execute(
            "SELECT * FROM mcf_mappings WHERE scope=? AND variant=? AND permit=?",
            (self.scope, variant, digest(asdict(permit))),
        ).fetchone()
        if enabled and not row:
            raise Problem("ineligible")
        return item, permit, row

    def public_availability(self, db, products):
        if self.cfg.market not in ("A39IBJ37TRP1C6","ATVPDKIKX0DER"):
            return
        for product in products:
            for variant in product["variants"]:
                try:
                    _, _, row = self.mapping(db, variant["id"])
                except Problem:
                    continue
                if row["verified"] and row["checked"] >= now() - 900 and row["available"] > 0:
                    variant["mcf"] = row["available"]
                    variant["localStock"] = variant["stock"]
                    variant["stock"] = max(variant["stock"], row["available"])

    def bind(self, db, lines):
        if not lines or len(lines) > 50 or self.cfg.market not in ("A39IBJ37TRP1C6","ATVPDKIKX0DER"):
            raise Problem("ineligible")
        bound = []
        for line in lines:
            item, permit, row = self.mapping(db, line["variant"])
            label = item["name"] + (" — " + item["label"] if item["label"] != "Standard" else "")
            if (
                item["sku"] != line["sku"]
                or label != line["name"]
                or type(line["qty"]) is not int
                or not 1 <= line["qty"] <= 20
            ):
                raise Problem("ineligible")
            bound.append(
                {
                    "variant": permit.variant,
                    "sellerSku": permit.sellerSku,
                    "qty": line["qty"],
                    "permit": row["permit"],
                }
            )
        if len({i["variant"] for i in bound}) != len(bound):
            raise Problem("ineligible")
        return bound

    def inventory(self, permits):
        rows = self.api.inventory(permits)
        indexed = {}
        for item in rows:
            sku = item["sellerSku"]
            if sku in indexed:
                raise Problem("ambiguous_inventory")
            indexed[sku] = item
        result: dict[str, int | None] = {}
        for permit in permits:
            item = indexed.get(permit.sellerSku)
            if (
                not item
                or item.get("asin") != permit.asin
                or item.get("productName") != permit.title
                or item.get("condition") not in ("NewItem", "New", "New Item")
            ):
                result[permit.variant] = None
                continue
            count = item["inventoryDetails"]["fulfillableQuantity"]
            if type(count) is not int or not 0 <= count <= 2_147_483_647:
                raise Problem("invalid_response")
            result[permit.variant] = count
        return result

    def check_stock(self, lines):
        stock = self.inventory([self.cfg.approvals[line["variant"]] for line in lines])
        for line in lines:
            available = stock.get(line["variant"])
            if available is None:
                raise Problem("identity")
            if available < line["qty"]:
                raise Problem("stock")

    def quote(self, db, lines, data):
        try:
            destination = address(data, self.cfg.country)
            bound = self.bind(db, lines)
            self.check_stock(bound)
            preview = self.api.preview(order_body(bound, destination))
            return shipping(preview, bound, self.cfg.currency), bound, destination
        except MALFORMED:
            raise Problem("invalid_response") from None

    def quote_snapshot(self, db, data, quote, key):
        # Salt the digest with the secret quote key so low-entropy address fields
        # cannot be recovered by guessing from a snapshot of the database.
        bound = self.bind(db, quote["items"])
        return digest([self.scope, key, address(data, self.cfg.country), bound, quote])

    def issue_quote(self, db, data, quote, key):
        snapshot = self.quote_snapshot(db, data, quote, key)
        db.execute("DELETE FROM mcf_quotes WHERE expires<=?", (now(),))
        db.execute("INSERT INTO mcf_quotes VALUES (?,?,?)", (digest(key), snapshot, now() + 600))

    def validate_quote(self, db, data, quote, key, *, consume=False):
        snapshot = self.quote_snapshot(db, data, quote, key)
        where = " FROM mcf_quotes WHERE key_hash=? AND snapshot=? AND expires>?"
        result = db.execute(("DELETE" if consume else "SELECT 1") + where, (digest(key), snapshot, now()))
        if not (result.rowcount if consume else result.fetchone()):
            raise Problem("quote_expired")

    def register(self, db, order_id, lines, fee):
        db.execute(
            "INSERT INTO mcf_orders(order_id,scope,ref,lines,fee) VALUES (?,?,?,?,?)",
            (order_id, self.scope, order_id, json.dumps(lines), fee),
        )

    def paid(self, db, order_id, live):
        if self._provider is None or live != (self.cfg.mode == "production"):
            raise Problem("payment")
        updated = db.execute(
            """UPDATE mcf_orders SET phase='queued' WHERE order_id=? AND scope=?
                                AND phase='awaiting'""",
            (order_id, self.scope),
        )
        if not updated.rowcount:
            raise Problem("payment")
        schedule(db, self.scope, "order", order_id)
        note(db, self.scope, order_id, "payment_verified")

    def admin(self, db, data):
        if self._provider is None:
            raise Problem("disabled")
        action = data.get("action")
        target = data.get("id", "")
        if not isinstance(target, str) or not isinstance(action, str):
            raise Problem("invalid_action")
        if action in ("enable", "disable"):
            if action == "enable":
                _, permit, _ = self.mapping(db, target, False)
                db.execute(
                    "INSERT OR REPLACE INTO mcf_mappings(scope,variant,permit) VALUES (?,?,?)",
                    (self.scope, target, digest(asdict(permit))),
                )
            elif not db.execute(
                "DELETE FROM mcf_mappings WHERE scope=? AND variant=?", (self.scope, target)
            ).rowcount:
                raise Problem("ineligible")
            schedule(db, self.scope, "inventory", "")
        elif action == "inventory":
            target = ""
            schedule(db, self.scope, "inventory", "")
        elif action in ("sync", "cancel"):
            row = db.execute(
                """SELECT m.phase,m.cancel,o.payment FROM mcf_orders m JOIN orders o
                                ON o.id=m.order_id WHERE m.order_id=? AND m.scope=?""",
                (target, self.scope),
            ).fetchone()
            if not row or row["phase"] in ("awaiting", "closed") or row["payment"] != "paid":
                raise Problem("inactive")
            if action == "cancel":
                if row["cancel"]:
                    raise Problem("inactive")
                db.execute("UPDATE mcf_orders SET cancel=1 WHERE order_id=?", (target,))
            schedule(db, self.scope, "order", target)
        else:
            raise Problem("invalid_action")
        note(db, self.scope, target, "admin_" + action)
        return target

    def dashboard(self, db):
        mappings = []
        for row in db.execute("SELECT id FROM variants"):
            try:
                item = candidate(db, row[0])
            except Problem:
                continue
            try:
                _, permit, saved = self.mapping(db, row[0], False)
                sku = permit.sellerSku
            except Problem:
                sku, saved = None, None
            mappings.append(
                {
                    "variant": row[0],
                    "name": item["name"],
                    "sku": item["sku"],
                    "label": item["label"],
                    "category": item["category"],
                    "fingerprint": digest(item),
                    "sellerSku": sku,
                    "enabled": bool(saved),
                    "verified": bool(saved and saved["verified"] and saved["checked"] >= now() - 900),
                    "stale": bool(saved and saved["checked"] and saved["checked"] < now() - 900),
                    "available": saved["available"] if saved else 0,
                    "checked": saved["checked"] if saved else None,
                }
            )
        orders = [
            dict(row) | {"shipments": json.loads(row["shipments"])}
            for row in db.execute(
                """
            SELECT m.order_id,m.ref,m.phase,m.remote,m.shipments,m.cancel,m.last_sync,m.fee,
                   o.payment,o.state,o.created,j.error,j.attempts,j.due,
                   (j.lease IS NOT NULL OR COALESCE(j.due<=?,0)) AS pending FROM mcf_orders m
            JOIN orders o ON o.id=m.order_id LEFT JOIN mcf_jobs j ON j.scope=m.scope
            AND j.kind='order' AND j.target=m.order_id WHERE m.scope=? ORDER BY m.rowid DESC""",
                (now(), self.scope),
            )
        ]
        events = [
            dict(row)
            for row in db.execute(
                """SELECT target,event,created FROM mcf_log
                         WHERE scope=? ORDER BY id DESC LIMIT 100""",
                (self.scope,),
            )
        ]
        jobs = [
            dict(row)
            for row in db.execute(
                """SELECT kind,target,error,attempts,due FROM mcf_jobs
                         WHERE scope=? AND error IS NOT NULL""",
                (self.scope,),
            )
        ]
        connection = db.execute(
            """SELECT event,created FROM mcf_log WHERE scope=?
                              AND event LIKE 'inventory:%' ORDER BY id DESC LIMIT 1""",
            (self.scope,),
        ).fetchone()
        return {
            "mode": self.cfg.mode,
            "region": self.cfg.region,
            "marketplace": self.cfg.market,
            "connection": dict(connection) if connection else None,
            "inventoryPending": bool(db.execute(
                """SELECT 1 FROM mcf_jobs WHERE scope=? AND kind='inventory'
                   AND (lease IS NOT NULL OR due<=?)""", (self.scope, now())
            ).fetchone()),
            "email": bool(self.cfg.smtp),
            "mappings": mappings,
            "orders": orders,
            "history": events,
            "failures": jobs,
        }

    def sync_inventory(self):
        with closing(self.connect()) as db:
            approved = []
            for variant in self.cfg.approvals:
                try:
                    approved.append(self.mapping(db, variant)[1])
                except Problem:
                    continue
        if not approved:
            return None, "no_mappings"
        stock = self.inventory(approved)
        with closing(self.connect()) as db, db:
            for permit in approved:
                count = stock[permit.variant]
                db.execute(
                    """UPDATE mcf_mappings SET available=?,checked=?,verified=?
                              WHERE scope=? AND variant=? AND permit=?""",
                    (
                        count or 0,
                        now(),
                        int(count is not None),
                        self.scope,
                        permit.variant,
                        digest(asdict(permit)),
                    ),
                )
        if None in stock.values():
            raise Problem("identity_mismatch")
        return 600, "verified"

    def current(self, db, job):
        leased = db.execute(
            """SELECT 1 FROM mcf_jobs WHERE scope=? AND kind=? AND target=?
                              AND lease=? AND until_time>?""",
            (self.scope, job["kind"], job["target"], job["lease"], now()),
        ).fetchone()
        if not leased:
            raise Problem("lost_lease")
        row = db.execute(
            """SELECT o.*,m.ref,m.phase,m.remote,m.cancel,m.shipments,m.lines,m.fee,m.misses
                            FROM orders o JOIN mcf_orders m ON o.id=m.order_id
                            WHERE m.scope=? AND m.order_id=? AND o.method='mcf' AND o.payment='paid' """,
            (self.scope, job["target"]),
        ).fetchone()
        if not row or not row["intent"] or row["phase"] in ("awaiting", "closed"):
            raise Problem("inactive")
        return row

    def save_status(self, db, row, state, terminal, remote, shipments):
        encoded = json.dumps(shipments, sort_keys=True)
        change = state != row["state"] or row["shipments"] != encoded
        phase = "closed" if terminal else "accepted"
        if not terminal and row["phase"] in ("cancel_sent", "cancel_rejected"):
            phase = row["phase"]
        db.execute(
            """UPDATE mcf_orders SET phase=?, remote=?, shipments=?,last_sync=?,misses=0
                      WHERE order_id=?""",
            (phase, remote, encoded, now(), row["id"]),
        )
        if change:
            if state in ("cancelled", "unfulfillable") and remote != "NOT_SUBMITTED":
                schedule(db, self.scope, "inventory", "")
            db.execute("UPDATE orders SET state=? WHERE id=?", (state, row["id"]))
            db.execute(
                "INSERT INTO records(order_id,event) VALUES (?,?)", (row["id"], "Amazon MCF · " + state)
            )
            if state != "processing":
                key = digest([row["id"], state, encoded])
                if (
                    db.execute(
                        "INSERT OR IGNORE INTO mcf_mail(id,order_id,state) VALUES (?,?,?)",
                        (key, row["id"], state),
                    ).rowcount
                    and self.cfg.smtp
                ):
                    schedule(db, self.scope, "mail", key)
        return (None if terminal else self.interval), remote

    def process_order(self, job):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = self.current(db, job)
            ref = row["ref"]
            lines = json.loads(row["lines"])
            if row["cancel"] and row["phase"] == "queued":
                return self.save_status(db, row, "cancelled", True, "NOT_SUBMITTED", [])
        if row["phase"] != "queued":
            # A previous process might have crashed after Amazon accepted the POST.
            # Never cancel an unknown order until its reference and lines are reconciled.
            try:
                result = self.api.get(ref)
            except Problem as error:
                if error.code != "not_found":
                    raise
                if row["phase"] != "sending" or row["cancel"]:
                    raise Problem("unconfirmed", True)
                if row["misses"] > 3:
                    # A second ambiguous submission must never trigger another POST,
                    # even if a dispatcher asks to reconcile the order repeatedly.
                    raise Problem("manual_review")
                if row["misses"] < 3:
                    with closing(self.connect()) as db, db:
                        db.execute("BEGIN IMMEDIATE")
                        self.current(db, job)
                        db.execute("UPDATE mcf_orders SET misses=misses+1 WHERE order_id=?", (ref,))
                    return 30, "awaiting_confirmation"
                # Only the original unique reference can ever be submitted again.
            else:
                outcome = shipment_state(result, ref, lines)
                with closing(self.connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    row = self.current(db, job)
                    timing = self.save_status(db, row, *outcome)
                    cancel = (
                        row["cancel"]
                        and not outcome[1]
                        and row["phase"] not in ("cancel_sent", "cancel_rejected")
                    )
                if cancel:
                    try:
                        self.api.cancel(ref)
                        phase, event = "cancel_sent", "cancellation_requested"
                    except Problem as exc:
                        if exc.code not in ("rejected", "conflict"):
                            raise
                        # A shipment can leave the warehouse during cancellation.
                        # Keep tracking it, without continually resending the cancellation.
                        phase, event = "cancel_rejected", "cancellation_rejected"
                    with closing(self.connect()) as db, db:
                        db.execute("BEGIN IMMEDIATE")
                        self.current(db, job)
                        db.execute(
                            "UPDATE mcf_orders SET phase=? WHERE order_id=? AND phase='accepted'",
                            (phase, ref),
                        )
                    return self.interval, event
                return timing

        with closing(self.connect()) as db:
            if self.cfg.country == "US":
                from store.parcels import releasable

                if not releasable(db, json.loads(row["items"]), self.cfg.mode != "production", row["id"]):
                    raise Problem("ineligible")
            if self.bind(db, json.loads(row["items"])) != lines:
                raise Problem("ineligible")
        destination = delivery(row,self.cfg.country)
        self.check_stock(lines)
        estimate = shipping(self.api.preview(order_body(lines, destination)), lines,self.cfg.currency)
        if estimate["fee"] != row["fee"]:
            raise Problem("fee_changed")
        body = order_body(lines, destination, ref)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self.current(db, job)
            if latest["cancel"]:
                return 0, "cancellation_pending"
            if db.execute("SELECT 1 FROM payment_reviews WHERE intent=? AND status<>'approved'",
                          (latest["intent"],)).fetchone():
                return self.interval, "payment_review"
            if self.cfg.mode == "production" or self.cfg.country == "US":
                from store.parcels import releasable

                if not releasable(db, json.loads(latest["items"]), self.cfg.mode != "production", latest["id"]):
                    raise Problem("ineligible")
            if (
                self.bind(db, json.loads(latest["items"])) != lines
                or delivery(latest,self.cfg.country) != destination
                or latest["intent"] != row["intent"]
                or latest["phase"] != row["phase"]
            ):
                raise Problem("ineligible")
            misses = 4 if row["phase"] == "sending" else 0
            db.execute("UPDATE mcf_orders SET phase='sending',misses=? WHERE order_id=?", (misses, ref))
        try:
            result = self.api.create(body)
        except Problem as exc:
            # A duplicate ID can surface as a 400. Reconcile even when the
            # response was not classified as a transient server failure.
            if exc.code in ("rejected", "conflict"):
                raise Problem("create_unconfirmed", True) from None
            raise
        if "order" in result:
            outcome = shipment_state(result, ref, lines)
        elif result.get("orderId") == ref and result.get("status") == "PROCESSING":
            outcome = ("processing", False, "PROCESSING", [])
        else:
            raise Problem("identity")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self.current(db, job)
            schedule(db, self.scope, "inventory", "")
            return self.save_status(db, latest, *outcome)

    def send_mail(self, key):
        if not self.cfg.smtp:
            raise Problem("mail_disabled")
        with closing(self.connect()) as db:
            row = db.execute(
                """SELECT o.email,m.state FROM mcf_mail m JOIN orders o ON o.id=m.order_id
                                JOIN mcf_orders a ON a.order_id=m.order_id
                                WHERE m.id=? AND m.sent IS NULL AND a.scope=?""",
                (key, self.scope),
            ).fetchone()
            if not row:
                return None, "already_sent"
            brand = cms.applied(db, self.cfg.mode != "production")["brand"]
        host, user, password, sender = self.cfg.smtp
        if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]+", row["email"]):
            raise Problem("invalid_recipient")
        message = EmailMessage()
        message["From"], message["To"] = sender, row["email"]
        message["Message-ID"] = f"<{key}@{sender.split('@')[1]}>"
        message["Subject"] = " ".join(brand["name"].split()) + " shipment update"
        message.set_content(
            "Order status: "
            + row["state"]
            + ". Sign in to your store account or use your original private order link."
        )
        try:
            with smtplib.SMTP_SSL(
                host, 465, timeout=self.cfg.timeout, context=ssl.create_default_context()
            ) as client:
                client.login(user, password)
                client.send_message(message)
        except (OSError, smtplib.SMTPException):
            raise Problem("mail_failure", True) from None
        with closing(self.connect()) as db, db:
            db.execute("UPDATE mcf_mail SET sent=? WHERE id=?", (now(), key))
        return None, "sent"

    def claim(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT * FROM mcf_jobs WHERE scope=? AND
                                ((lease IS NULL AND due<=?) OR (lease IS NOT NULL AND until_time<=?))
                                ORDER BY due,rowid LIMIT 1""",
                (self.scope, now(), now()),
            ).fetchone()
            if not row:
                return None
            lease = secrets.token_hex(16)
            # Consume this deadline. A fresh inventory request during the call
            # sets a new deadline without taking the current worker's lease.
            db.execute(
                """UPDATE mcf_jobs SET lease=?,until_time=?,due=NULL WHERE scope=? AND kind=? AND target=?""",
                (lease, now() + 300, self.scope, row["kind"], row["target"]),
            )
            return dict(row) | {"lease": lease}

    def tick(self):
        if self._provider is None:
            return False
        job = self.claim()
        if not job:
            return False
        kind, target = job["kind"], job["target"]
        attempts, error = 0, None
        try:
            if kind == "inventory":
                delay, event = self.sync_inventory()
            elif kind == "order":
                delay, event = self.process_order(job)
            elif kind == "mail":
                delay, event = self.send_mail(target)
            else:
                raise Problem("invalid_job")
        except Exception as exc:  # noqa: BLE001 - untrusted provider errors must not leak to logs
            issue = (
                exc
                if isinstance(exc, Problem)
                else Problem("invalid_response" if isinstance(exc, MALFORMED) else "worker_failure", True)
            )
            event = error = issue.code
            attempts = job["attempts"] + 1
            retry = issue.retry or issue.code in ("conflict", "invalid_response")
            delay = (
                max(issue.delay, min(900, 2**attempts) + random.randint(0, 3))
                if retry and attempts < 8
                else None
            )
            if kind == "inventory" and delay is None:
                delay = 900
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if kind == "order":
                pending = db.execute(
                    """SELECT phase FROM mcf_orders WHERE order_id=? AND cancel=1
                                       AND phase IN ('queued','accepted')""",
                    (target,),
                ).fetchone()
                if pending and (pending["phase"] == "queued" or not error):
                    delay = 0
            updated = db.execute(
                """UPDATE mcf_jobs SET lease=NULL,until_time=NULL,
                                    due=CASE WHEN kind='inventory' AND due IS NOT NULL AND ? IS NULL
                                             THEN due ELSE ? END,error=?,attempts=?
                                    WHERE scope=? AND kind=? AND target=? AND lease=?""",
                (
                    error,
                    None if delay is None else now() + delay,
                    error,
                    attempts,
                    self.scope,
                    kind,
                    target,
                    job["lease"],
                ),
            )
            if updated.rowcount:
                note(db, self.scope, target, kind + ":" + event)
        return True

    def run(self, stop):
        if self._provider is None:
            return
        with closing(self.connect()) as db, db:
            db.execute(
                """INSERT INTO mcf_jobs(scope,kind,target,due) VALUES (?,'inventory','',?)
                   ON CONFLICT(scope,kind,target) DO UPDATE SET due=excluded.due
                   WHERE mcf_jobs.due IS NULL AND mcf_jobs.lease IS NULL
                   AND coalesce(mcf_jobs.error,'')<>'recovery_review'""",
                (self.scope, now()),
            )
        while not stop.is_set():
            try:
                if not self.tick():
                    stop.wait(1)
            except Exception:  # noqa: BLE001 - keep the worker alive without exposing payloads
                logging.getLogger(__name__).error("MCF worker unavailable. Retrying.")
                stop.wait(5)
