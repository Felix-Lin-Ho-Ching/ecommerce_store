"""Customer requests, return decisions and parcel exceptions."""

import json
import secrets
from datetime import UTC, datetime, timedelta

from . import mail, market, parcels, payments, supply
from .common import check, field, number, rows

SCHEMA = """
CREATE TABLE replacements(ticket INTEGER PRIMARY KEY,variant TEXT,qty INTEGER,carrier TEXT,tracking TEXT);
CREATE TABLE shipping_addresses(oid TEXT PRIMARY KEY,street TEXT,city TEXT,state TEXT);
CREATE TABLE policy_records(oid TEXT PRIMARY KEY,version INTEGER,offer TEXT,promise TEXT);
CREATE TABLE package_items(oid TEXT,variant TEXT,qty INTEGER,PRIMARY KEY(oid,variant));
CREATE TABLE approvals(ticket INTEGER PRIMARY KEY,decision TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE shipping_attempts(rate TEXT PRIMARY KEY,oid TEXT,kind TEXT,status TEXT);
CREATE TABLE alert_log(code TEXT PRIMARY KEY,created INTEGER);
CREATE TABLE campaigns_sent(ref TEXT PRIMARY KEY,created INTEGER)
"""


def message(db, email, body):
    mail.enqueue(db, "service", email, detail=body)


# An email is a notification destination, never proof of ownership. Unclaimed
# orders and legacy inquiries without authenticated authors stay private.
OWNED = """((cases.oid IS NULL AND cases.customer_id=:uid) OR
           EXISTS(SELECT 1 FROM orders o WHERE o.id=cases.oid AND o.customer_id=:uid))"""


def ticket(db, kind, email, summary, oid=None, reference=None, customer_id=None):
    ref = reference or "CASE-" + secrets.token_hex(7).upper()
    db.execute(
        """INSERT OR IGNORE INTO cases(oid,kind,email,summary,state,priority,reference,customer_id)
        VALUES(?,?,?,?,'Open','Normal',?,?)""",
        (oid, kind, email, summary, ref, customer_id),
    )
    return ref


def days(db):
    return int(
        dict(db.execute("SELECT key,value FROM settings")).get("dispatch_days", "3")
    )


def delivery_window(db, lines):
    settings = dict(db.execute("SELECT key,value FROM settings"))
    due = (datetime.now(UTC).date() + timedelta(days=days(db))).isoformat()
    incoming = [r["incoming"]["due"] for r in lines if r.get("incoming")]
    if incoming:
        due = max(due, *incoming)
    window = {"dispatch": due}
    for key in ("earliest", "latest"):
        transit = int(settings.get(key, "0"))
        if transit:
            window[key] = (
                datetime.fromisoformat(due).date() + timedelta(days=transit)
            ).isoformat()
    return window


def snapshot(db, oid, quote, addr):
    if addr:
        db.execute(
            "INSERT INTO shipping_addresses VALUES(?,?,?,?)",
            (oid, addr["street"], addr["suburb"], addr["state"]),
        )
    due = quote.get("window", {}).get("dispatch", "")
    if quote["method"] != "mcf":
        db.execute("INSERT INTO promises VALUES(?,?,NULL)", (oid, due))
    db.execute(
        "INSERT INTO policy_records SELECT ?,applied,?,? FROM cms_state",
        (oid, quote["code"], due if quote["method"] != "mcf" else ""),
    )


def summary(db, order, private):
    oid = order["id"]
    promise = db.execute(
        "SELECT due,delay FROM promises WHERE oid=?", (oid,)
    ).fetchone()
    if promise:
        order["promise"] = dict(promise)
    if private:
        order["packages"] = rows(
            db, "SELECT carrier,tracking,state FROM packages WHERE oid=?", (oid,)
        )
        order["cases"] = rows(
            db, "SELECT reference,state,kind FROM cases WHERE oid=?", (oid,)
        )


def requests(db, user, data):
    check(user and user["role"] == "customer", "Customer sign-in required.", 403)
    action = field(data, "action")
    if action == "reply":
        ref = field(data, "reference")
        case = db.execute(
            "SELECT id FROM cases WHERE reference=:ref AND " + OWNED,
            {"ref": ref, "uid": user["id"]},
        ).fetchone()
        check(case, "Request unavailable.", 404)
        db.execute(
            "INSERT INTO messages(ticket,author,body,internal) VALUES(?,?,?,0)",
            (case["id"], "Customer", field(data, "body", 1500)),
        )
        db.execute(
            "UPDATE cases SET state='Open',updated=CURRENT_TIMESTAMP WHERE id=?",
            (case["id"],),
        )
        db.execute("UPDATE request_updates SET status='New' WHERE id=?", (ref,))
        return {"reference": ref}
    oid = field(data, "id")
    o = db.execute(
        "SELECT * FROM orders WHERE id=? AND customer_id=? AND payment='paid'",
        (oid, user["id"]),
    ).fetchone()
    check(o, "Order unavailable.", 409)
    if action in ("cancel", "address"):
        check(
            o["state"] in ("processing", "prepared")
            and o["method"] != "mcf"
            and not db.execute(
                "SELECT 1 FROM packages WHERE oid=? UNION ALL SELECT 1 FROM shipping_attempts WHERE oid=? AND status<>'Not purchased'",
                (oid, oid),
            ).fetchone(),
            "Shipping has started. Please contact support.",
            409,
        )
        if action == "cancel":
            db.execute("UPDATE orders SET state='cancelled' WHERE id=?", (oid,))
            text = "Customer cancelled before dispatch. Refund review required."
        else:
            saved = db.execute(
                "SELECT * FROM shipping_addresses WHERE oid=?", (oid,)
            ).fetchone()
            check(saved, "Please contact support to change this address.")
            address = market.location(
                {
                    "street": field(data, "street", 80),
                    "suburb": saved["city"],
                    "state": saved["state"],
                    "postcode": o["postcode"],
                    "country": "US",
                }
            )
            db.execute(
                "UPDATE orders SET address=? WHERE id=?",
                (", ".join(address[k] for k in ("street", "suburb", "state")), oid),
            )
            db.execute(
                "UPDATE shipping_addresses SET street=? WHERE oid=?",
                (address["street"], oid),
            )
            db.execute("DELETE FROM shipment_quotes WHERE oid=?", (oid,))
            text = "Delivery street updated. City, state and ZIP are unchanged."
        message(db, o["email"], oid + " · " + text)
        db.execute("INSERT INTO records(order_id,event) VALUES(?,?)", (oid, text))
        return {"reference": ticket(db, action, o["email"], text, oid)}
    if action == "accept":
        check(
            db.execute(
                "UPDATE promises SET delay=NULL WHERE oid=? AND delay IS NOT NULL",
                (oid,),
            ).rowcount,
            "No delay to acknowledge.",
        )
        db.execute(
            "INSERT INTO records(order_id,event) VALUES(?,'Revised dispatch date accepted')",
            (oid,),
        )
        return {"ok": True}
    kind = field(data, "kind")
    check(
        action == "case"
        and kind
        in (
            "Exchange",
            "Warranty",
            "Lost parcel",
            "Damaged item",
            "Complaint",
            "Support",
        )
    )
    if kind in ("Exchange", "Warranty", "Damaged item"):
        check(o["state"] == "delivered", "This request requires delivery first.")
    reason = field(data, "body", 1000)
    if kind == "Exchange":
        check(o["method"] != "mcf", "Contact support for an Amazon return.")
    ref = ticket(db, kind, user["email"], reason, oid)
    message(db, user["email"], "We received " + ref + " for " + oid + ".")
    return {"reference": ref}


def portal(db, user):
    check(user and user["role"] == "customer", "Sign in first.", 403)
    items = rows(
        db,
        "SELECT id,reference,summary,state,kind,oid FROM cases WHERE "
        + OWNED
        + " ORDER BY updated DESC, id DESC",
        {"uid": user["id"]},
    )
    for case in items:
        case["messages"] = rows(
            db,
            "SELECT author,body,created FROM messages WHERE ticket=? AND internal=0 ORDER BY id",
            (case["id"],),
        )
        case["labels"] = rows(
            db,
            "SELECT url,tracking FROM labels WHERE oid=? AND kind='return'",
            (case["oid"],),
        )
    return {"tickets": items}


PAGE_SIZE = 40
CLOSED = "state IN ('Closed','Replaced','Declined')"
AGENTS = """SELECT id,email FROM users u WHERE hash IS NOT NULL AND
    NOT EXISTS (SELECT 1 FROM employees WHERE user_id=u.id AND active=0) AND
    (role='admin' OR (role='staff' AND EXISTS (
        SELECT 1 FROM permission_sets ps,json_each(ps.permissions) p WHERE ps.staff=u.id AND p.value='care')))"""


def page_info(query, total):
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(pages, number({"page": query.get("page", ["1"])[0]}, "page"))
    return {"page": page, "pages": pages, "total": total}, (
        PAGE_SIZE,
        (page - 1) * PAGE_SIZE,
    )


def care(db, query):
    queue = query.get("queue", ["all"])[0]
    check(queue in ("open", "closed", "all"))
    condition = {"all": "1", "open": "NOT " + CLOSED, "closed": CLOSED}[queue]
    stats = dict(
        db.execute(f"""SELECT count(*) AS total,count(*) FILTER(WHERE priority='Urgent') AS urgent,
        count(*) FILTER(WHERE assignee IS NULL) AS unassigned FROM cases WHERE {condition}""").fetchone()
    )
    page, limits = page_info(query, stats["total"])
    tickets = rows(
        db,
        f"""SELECT * FROM cases WHERE {condition}
                         ORDER BY ({CLOSED}),updated DESC,id DESC LIMIT ? OFFSET ?""",
        limits,
    )
    ids = json.dumps([t["id"] for t in tickets])
    return {
        **stats,
        **page,
        "queue": queue,
        "tickets": tickets,
        "messages": rows(
            db,
            "SELECT * FROM messages WHERE ticket IN (SELECT value FROM json_each(?)) ORDER BY id DESC",
            (ids,),
        ),
        "agents": rows(db, AGENTS),
        "variants": rows(db, "SELECT id,sku,stock FROM variants WHERE active=1"),
        "replacements": rows(
            db,
            "SELECT * FROM replacements WHERE ticket IN (SELECT value FROM json_each(?))",
            (ids,),
        ),
    }


def service(db, user, demo, data):
    case = db.execute(
        "SELECT * FROM cases WHERE id=?", (number(data, "ticket"),)
    ).fetchone()
    check(case, "Case no longer exists.", 404)
    action = field(data, "action")
    tid, oid = case["id"], case["oid"]
    if action == "assign":
        uid = number(data, "assignee")
        priority = field(data, "priority")
        check(
            priority in ("Normal", "Urgent")
            and db.execute(AGENTS + " AND u.id=?", (uid,)).fetchone()
        )
        db.execute(
            "UPDATE cases SET assignee=?,priority=?,updated=CURRENT_TIMESTAMP WHERE id=?",
            (uid, priority, tid),
        )
        return tid
    if action == "replacement":
        check(
            oid
            and case["state"] == "Approved"
            and not db.execute(
                "SELECT 1 FROM replacements WHERE ticket=?", (tid,)
            ).fetchone(),
            "Approve the case first. One replacement per case.",
            409,
        )
        v = supply.variant(db, data)
        o = db.execute(
            "SELECT * FROM orders WHERE id=? AND payment='paid'", (oid,)
        ).fetchone()
        check(
            o
            and o["state"] in ("shipped", "delivered", "exception")
            and o["method"] != "mcf"
            and not payments.held(db, o["intent"]),
            "Original order unavailable.",
            409,
        )
        check(
            parcels.releasable(db, [{"variant": v["id"], "sku": v["sku"]}], demo, oid, replacement=True),
            "Check active stock and approval.",
        )
        qty = number(data, "qty", 1, 20)
        carrier = field(data, "carrier")
        tracking = field(data, "tracking")
        supply.change_stock(
            db, v["id"], -qty, "Replacement " + case["reference"], case["reference"]
        )
        db.execute(
            "INSERT INTO replacements VALUES(?,?,?,?,?)",
            (tid, v["id"], qty, carrier, tracking),
        )
        cost = db.execute(
            "SELECT cents FROM costs WHERE variant=?", (v["id"],)
        ).fetchone()
        if cost:
            db.execute(
                "INSERT INTO expenses(category,amount,note) VALUES('Replacement',?,?)",
                (cost[0] * qty, case["reference"]),
            )
        body = "Replacement dispatched. " + carrier + " " + tracking
        state = "Replaced"
    else:
        check(action in ("reply", "note", "decide"))
        body = field(data, "body", 1500)
        state = (
            field(data, "state")
            if action == "decide"
            else ("Waiting for customer" if action == "reply" else case["state"])
        )
        if action == "decide":
            check(state in ("Approved", "Declined", "Received", "In review", "Closed"))
            if state in ("Approved", "Declined"):
                db.execute(
                    "INSERT OR REPLACE INTO approvals(ticket,decision) VALUES(?,?)",
                    (tid, state),
                )
    db.execute(
        "UPDATE cases SET state=?,updated=CURRENT_TIMESTAMP WHERE id=?", (state, tid)
    )
    db.execute(
        "INSERT INTO messages(ticket,author,body,internal) VALUES(?,?,?,?)",
        (tid, "Support", body, action == "note"),
    )
    former_owner = db.execute(
        "SELECT 1 FROM users WHERE id=? AND role='deleted'", (case["customer_id"],)
    ).fetchone()
    if former_owner:
        check(
            action != "reply",
            "This customer's account was deleted. Add a private note instead.",
            409,
        )
    elif action != "note":
        owner = db.execute(
            """SELECT u.email FROM users u JOIN orders o ON u.id=o.customer_id
                              WHERE o.id=? AND u.role='customer'""",
            (oid,),
        ).fetchone()
        # Service conversations follow the claimed account. An alternate checkout
        # email can receive order notices, but no copy of the owner's replies.
        recipient = owner[0] if owner else case["email"]
        message(db, recipient, case["reference"] + " · " + state + "\n" + body)
    if case["reference"].startswith("REQ-"):
        db.execute(
            "INSERT OR REPLACE INTO request_updates VALUES(?,?)",
            (case["reference"], "Closed" if state == "Closed" else "In review"),
        )
    return tid


def shipping(db, query):
    total = db.execute(
        "SELECT count(*) FROM orders WHERE payment='paid' AND method<>'mcf'"
    ).fetchone()[0]
    page, limits = page_info(query, total)
    orders = rows(
        db,
        """SELECT o.id,o.method,o.name,o.address,o.postcode,o.state,o.items,p.due,p.delay
        FROM orders o LEFT JOIN promises p ON p.oid=o.id WHERE o.payment='paid' AND o.method<>'mcf'
        ORDER BY (o.state IN ('delivered','cancelled')),o.rowid DESC LIMIT ? OFFSET ?""",
        limits,
    )
    for o in orders:
        o["items"] = json.loads(o["items"])
    ids = json.dumps([o["id"] for o in orders])
    return {
        **page,
        "orders": orders,
        "packages": rows(
            db,
            "SELECT * FROM packages WHERE oid IN (SELECT value FROM json_each(?)) ORDER BY id DESC",
            (ids,),
        ),
        "picks": rows(
            db,
            "SELECT * FROM picks WHERE oid IN (SELECT value FROM json_each(?)) ORDER BY rowid DESC",
            (ids,),
        ),
        "codes": rows(
            db, "SELECT variant,barcode FROM merchandising WHERE barcode<>''"
        ),
        "quotes": rows(
            db,
            "SELECT * FROM shipment_quotes WHERE expires>unixepoch() AND oid IN (SELECT value FROM json_each(?))",
            (ids,),
        ),
        "labels": rows(
            db,
            "SELECT * FROM labels WHERE oid IN (SELECT value FROM json_each(?)) ORDER BY created DESC",
            (ids,),
        ),
        "pending": rows(db, "SELECT * FROM shipping_attempts WHERE status='Pending'"),
    }


def dispatch(db, user, demo, data):
    action = field(data, "action")
    if action == "bulk":
        ids = field(data, "orders", 3000).split()
        check(0 < len(ids) <= 100)
        for oid in ids:
            order = db.execute(
                "SELECT * FROM orders WHERE id=? AND state='processing' AND method<>'mcf' AND payment='paid'",
                (oid,),
            ).fetchone()
            check(
                order
                and not payments.held(db, order["intent"])
                and parcels.releasable(db, json.loads(order["items"]), demo, oid)
                and not db.execute("SELECT 1 FROM owed WHERE oid=?", (oid,)).fetchone(),
                "A selected order cannot be prepared.",
                409,
            )
            db.execute("UPDATE orders SET state='prepared' WHERE id=?", (oid,))
            db.execute(
                "INSERT INTO records(order_id,event) VALUES(?,'Order prepared')", (oid,)
            )
        return " ".join(ids)
    oid = field(data, "id")
    o = db.execute(
        "SELECT * FROM orders WHERE id=? AND payment='paid' AND method<>'mcf'", (oid,)
    ).fetchone()
    check(o, "Order unavailable.", 409)
    if action == "delay":
        check(
            o["state"] in ("processing", "prepared", "assigned", "packing"),
            "Order already shipped.",
        )
        due = supply.day(data)
        reason = field(data, "reason", 500)
        db.execute("INSERT OR REPLACE INTO promises VALUES(?,?,?)", (oid, due, reason))
        event = "Revised dispatch date " + due
        detail = reason
    elif action == "package":
        check(
            o["method"] == "parcel"
            and o["state"] in ("processing", "prepared", "packing")
            and not payments.held(db, o["intent"]),
            "Unable to dispatch.",
            409,
        )
        items = json.loads(o["items"])
        check(
            parcels.releasable(db, items, demo, oid)
            and not db.execute("SELECT 1 FROM owed WHERE oid=?", (oid,)).fetchone(),
            "Check approval and stock.",
            409,
        )
        packed = {}
        partial = False
        for i, line in enumerate(items):
            vid = line["variant"]
            sent = db.execute(
                "SELECT qty FROM package_items WHERE oid=? AND variant=?", (oid, vid)
            ).fetchone()
            remainder = line["qty"] - (sent[0] if sent else 0)
            qty = number(data, "qty" + str(i), 0, remainder)
            partial |= qty < remainder
            if qty:
                packed[vid] = qty
                db.execute(
                    """INSERT INTO package_items VALUES(?,?,?) ON CONFLICT(oid,variant)
                    DO UPDATE SET qty=qty+excluded.qty""",
                    (oid, vid, qty),
                )
        check(packed, "Include at least one unit.")
        carrier = field(data, "carrier", 80)
        tracking = field(data, "tracking", 100)
        check(
            db.execute(
                "INSERT OR IGNORE INTO packages(oid,carrier,tracking,lines,state) VALUES(?,?,?,?,'Shipped')",
                (oid, carrier, tracking, json.dumps(packed)),
            ).rowcount,
            "Tracking number in use.",
            409,
        )
        detail = carrier + " " + tracking
        event = "Part of order shipped" if partial else "Shipped"
        db.execute(
            "UPDATE orders SET state=?,carrier=? WHERE id=?",
            ("packing" if partial else "shipped", detail, oid),
        )
    elif action == "received":
        check(
            db.execute(
                "UPDATE packages SET state='Delivered' WHERE oid=? AND id=? AND state<>'Delivered'",
                (oid, number(data, "package")),
            ).rowcount,
            "Package unavailable.",
        )
        if (
            o["state"] == "shipped"
            and not db.execute(
                "SELECT 1 FROM packages WHERE oid=? AND state<>'Delivered'", (oid,)
            ).fetchone()
        ):
            db.execute("UPDATE orders SET state='delivered' WHERE id=?", (oid,))
        event, detail = "Package delivered", str(number(data, "package"))
    else:
        check(False)
    db.execute(
        "INSERT INTO records(order_id,event,detail) VALUES(?,?,?)", (oid, event, detail)
    )
    message(db, o["email"], oid + " · " + event + "\n" + detail)
    return oid
