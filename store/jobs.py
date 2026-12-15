"""Small bounded maintenance jobs for a single-store deployment."""

import hmac
import logging
import os
import shutil
import time
from contextlib import closing
from threading import Lock

from . import carrier, mail, marketing
from .common import address, check, rows, valid

_lock = Lock()
_views = 0


def viewed():
    global _views
    with _lock:
        _views += 1


def feedback(db, data, auth, demo):
    key = os.getenv("MAIL_EVENTS_KEY", "")
    check(
        not demo
        and len(key) >= 32
        and hmac.compare_digest(auth.encode(), ("Bearer " + key).encode()),
        "Unknown mail event.",
        403,
    )
    items = data if isinstance(data, list) else [data]
    check(len(items) <= 100)
    for item in items:
        check(isinstance(item, dict))
        email = address(item, False)
        kind = str(item.get("event", "")).lower().replace("_", "")
        if kind in ("hardbounce", "spam", "complaint", "blocked", "unsubscribed"):
            marketing.remove(db, email)
            if kind != "unsubscribed":
                db.execute(
                    "INSERT OR REPLACE INTO suppression(email,reason) VALUES(?,?)",
                    (email, kind),
                )
        if kind in ("hardbounce", "softbounce", "delivered", "blocked", "spam"):
            db.execute(
                """INSERT INTO funnel VALUES(date('now'),?,1)
                ON CONFLICT(day,event) DO UPDATE SET hits=hits+1""",
                ("mail " + kind,),
            )
    return {"ok": True}


def notify(db, demo, base, now):
    for row in rows(
        db,
        """SELECT w.*,u.email,p.name,p.id FROM watches w JOIN users u ON u.id=w.customer
            JOIN variants v ON v.id=w.variant JOIN products p ON v.product_id=p.id
            WHERE p.active AND v.active AND v.stock>0 AND u.role='customer' LIMIT 50""",
    ):
        mail.enqueue(
            db,
            "restock",
            row["email"],
            detail=row["name"]
            + " is available again. "
            + base
            + "/products/"
            + row["id"],
        )
        db.execute(
            "DELETE FROM watches WHERE customer=? AND variant=?",
            (row["customer"], row["variant"]),
        )
    if demo or (
        os.getenv("MARKETING_SENDER") and os.getenv("MARKETING_POSTAL_ADDRESS")
    ):
        for r in rows(
            db,
            """SELECT r.customer,u.email,c.key,max(b.updated) AS latest FROM reminders r
           JOIN users u ON u.id=r.customer JOIN consent c ON c.email=u.email
           JOIN subscriptions s ON s.email=u.email JOIN baskets b ON b.owner='customer:'||r.customer
           WHERE r.enabled AND c.confirmed IS NOT NULL AND u.role='customer' AND r.last<? AND
           NOT EXISTS(SELECT 1 FROM orders WHERE customer_id=u.id AND payment='pending')
           GROUP BY r.customer HAVING latest>r.last AND latest<? AND latest>? LIMIT 50""",
            (now - 604800, now - 86400, now - 14 * 86400),
        ):
            campaign = db.execute(
                "INSERT INTO campaigns(subject,body,recipients) VALUES(?,?,1)",
                (
                    "Your saved items",
                    "Sign in to review your saved items at " + base + "/cart",
                ),
            ).lastrowid
            mail.enqueue(
                db,
                "campaign",
                r["email"],
                campaign=campaign,
                consent=r["key"],
                reminder=r["customer"],
            )
            db.execute(
                "UPDATE reminders SET last=? WHERE customer=?", (now, r["customer"])
            )
    recipient = os.getenv("STORE_ALERT_EMAIL", "")
    if demo or not valid(recipient):
        return
    low = rows(
        db,
        """SELECT v.sku FROM variants v JOIN products p ON p.id=v.product_id
      LEFT JOIN merchandising m ON m.variant=v.id WHERE v.active AND p.active AND v.stock<=coalesce(m.threshold,5) LIMIT 12""",
    )
    issues = {
        "Low inventory": ", ".join(v["sku"] for v in low),
        "Mail delivery failures": db.execute(
            "SELECT count(*) FROM outbox WHERE status='failed'"
        ).fetchone()[0],
        "Backup failure": db.execute("SELECT failed FROM maintenance").fetchone()[0],
        "Unresolved orders": db.execute(
            "SELECT count(*) FROM orders WHERE payment='paid' AND state IN ('cancelled','exception','unfulfillable')"
        ).fetchone()[0],
        "Unconfirmed shipment labels": db.execute(
            "SELECT count(*) FROM shipping_attempts WHERE status='Pending'"
        ).fetchone()[0],
        "Overdue dispatch": db.execute(
            "SELECT count(*) FROM promises JOIN orders ON orders.id=oid WHERE payment='paid' AND state IN ('processing','prepared','packing') AND due<date('now')"
        ).fetchone()[0],
    }
    for name, count in issues.items():
        if (
            count
            and db.execute(
                """INSERT INTO alert_log VALUES(?,?) ON CONFLICT(code)
            DO UPDATE SET created=excluded.created WHERE alert_log.created<?""",
                (name, now, now - 86400),
            ).rowcount
        ):
            mail.enqueue(
                db,
                "alert",
                recipient,
                detail=name + " · " + str(count) + "\nReview the admin work queue.",
            )


def maintenance(db, demo, base, now):
    global _views
    with _lock:
        if _views:
            db.execute(
                "INSERT INTO funnel VALUES(date('now'),'product',?) ON CONFLICT(day,event) DO UPDATE SET hits=hits+excluded.hits",
                (_views,),
            )
            _views = 0
    db.execute("DELETE FROM baskets WHERE updated<?", (now - 30 * 86400,))
    db.execute("DELETE FROM basket_reviews WHERE created<?", (now - 86400,))
    db.execute(
        "DELETE FROM basket_orders WHERE oid IN (SELECT id FROM orders WHERE payment<>'pending')"
    )
    db.execute("DELETE FROM shipment_quotes WHERE expires<?", (now,))
    db.execute("DELETE FROM funnel WHERE day<date('now','-400 days')")
    notify(db, demo, base, now)
    db.execute("INSERT OR REPLACE INTO automation VALUES('jobs',?,'Running')", (now,))


def run(connect, demo, base, stop):
    while not stop.is_set():
        try:
            now = int(time.time())
            with closing(connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                maintenance(db, demo, base, now)
                pending = rows(
                    db,
                    """SELECT l.* FROM labels l LEFT JOIN automation a ON a.id='track:'||l.id
                    WHERE l.url<>'' AND unixepoch(l.created)>?-45*86400 AND (a.last IS NULL OR
                    (a.last<? AND a.detail NOT IN ('DELIVERED','RETURNED'))) ORDER BY a.last LIMIT 3""",
                    (now, now - 3600),
                )
            if carrier.mode(demo) in ("Test", "Live"):
                for label in pending:
                    status = carrier.status_for(label)
                    with closing(connect()) as db, db:
                        carrier.record_status(db, label, status)
        except Exception:  # noqa: BLE001 - customer details must not appear in operational logs
            logging.getLogger(__name__).error("Store automation failed. Retrying.")
        stop.wait(60)


def health(db):
    if os.getenv("STORE_MONITORING") != "1":
        return True
    return (
        bool(
            db.execute(
                "SELECT 1 FROM automation WHERE id='jobs' AND last>unixepoch()-240"
            ).fetchone()
        )
        and bool(
            db.execute(
                "SELECT 1 FROM maintenance WHERE failed=0 AND unixepoch(backup)>unixepoch()-93600"
            ).fetchone()
        )
        and not db.execute(
            "SELECT 1 FROM outbox WHERE status IN ('queued','sending') AND due<unixepoch()-1800"
        ).fetchone()
        and shutil.disk_usage(os.environ["DATABASE_PATH"]).free > 100 * 1024 * 1024
    )
