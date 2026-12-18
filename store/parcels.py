"""Manual carrier timeline, separate from local drivers and Amazon."""

import json
import os

from . import eligibility, mail, payments
from .common import check, field, rows

SCHEMA = """
CREATE TABLE parcel_events(id INTEGER PRIMARY KEY,order_id TEXT NOT NULL,actor TEXT NOT NULL,
 event TEXT NOT NULL,carrier TEXT,tracking TEXT,note TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX parcel_order ON parcel_events(order_id)
"""
EVENTS = {
    "dispatch": (("processing", "prepared"), "shipped", "Shipped"),
    "correct": (("shipped", "exception", "delivered"), None, "Tracking corrected"),
    "exception": (("shipped",), "exception", "Delivery exception"),
    "resume": (("exception",), "shipped", "Delivery resumed"),
    "cancel": (
        ("processing", "prepared", "exception"),
        "cancelled",
        "Shipment cancelled",
    ),
    "deliver": (("shipped",), "delivered", "Delivered"),
}


def approved(lines, demo):
    allowed = os.getenv("APPROVED_SKUS", "").split(",")
    return demo or (
        bool(lines)
        and all(line.get("sku") and line["sku"] in allowed for line in lines)
    )


def releasable(db, lines, demo, oid, *, replacement=False):
    return approved(lines, demo) and all(
        db.execute(
            """SELECT 1 FROM variants v JOIN products p ON p.id=v.product_id
               WHERE v.id=? AND v.sku=? AND v.active=1 AND p.active=1""",
            (line.get("variant"), line.get("sku")),
        ).fetchone()
        for line in lines
    ) and eligibility.release(db, lines, demo, oid, replacement)


def dashboard(db, user, demo, query):
    return {
        "orders": rows(
            db,
            "SELECT id,state,carrier,payment FROM orders WHERE method='parcel' AND payment='paid' ORDER BY rowid DESC",
        ),
        "events": rows(db, "SELECT * FROM parcel_events ORDER BY id DESC"),
        "actions": {k: v[0] for k, v in EVENTS.items()},
    }


def change(db, user, demo, data, *, legacy=False):
    oid = field(data, "id")
    order = db.execute(
        "SELECT * FROM orders WHERE method='parcel' AND id=? AND payment='paid'", (oid,)
    ).fetchone()
    action = field(data, "action")
    check(
        order and action in EVENTS and order["state"] in EVENTS[action][0],
        "Shipment unavailable or status changed.",
        409,
    )
    if action == "deliver":
        check(
            not db.execute(
                "SELECT 1 FROM packages WHERE oid=? AND state<>'Delivered'", (oid,)
            ).fetchone(),
            "Confirm individual deliveries in Packing & labels.",
            409,
        )
    if action in ("dispatch", "resume"):
        check(
            not db.execute("SELECT 1 FROM owed WHERE oid=?", (oid,)).fetchone(),
            "Receive outstanding items first.",
            409,
        )
        check(
            releasable(db, json.loads(order["items"]), demo, oid),
            "Unapproved or inactive SKU.",
            403,
        )
        check(not payments.held(db, order["intent"]), "Payment under review.", 409)
    state, event = EVENTS[action][1:]
    if action in ("dispatch", "correct"):
        carrier = field(data, "carrier", 200)
        tracking = field(data, "tracking", 100, optional=legacy)
    else:
        last = db.execute(
            "SELECT carrier,tracking FROM parcel_events WHERE order_id=? ORDER BY id DESC LIMIT 1",
            (oid,),
        ).fetchone()
        carrier, tracking = last or (order["carrier"] or "", "")
    note = field(data, "note", 400, optional=action in ("dispatch", "deliver"))
    detail = (carrier + " " + tracking).strip()
    db.execute(
        "INSERT INTO parcel_events(order_id,actor,event,carrier,tracking,note) VALUES(?,?,?,?,?,?)",
        (oid, user["email"], event, carrier, tracking, note),
    )
    db.execute(
        "UPDATE orders SET state=?,carrier=? WHERE id=?",
        (state or order["state"], detail, oid),
    )
    db.execute(
        "INSERT INTO records(order_id,event,detail) VALUES(?,?,?)", (oid, event, detail)
    )
    if action in ("dispatch", "deliver"):
        mail.notify(db, oid, event, detail)
    else:
        mail.enqueue(
            db,
            "cancel" if action == "cancel" else "delivery",
            order["email"],
            order=oid,
            detail=event + " " + detail,
        )
    return oid
