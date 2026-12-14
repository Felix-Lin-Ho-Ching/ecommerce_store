"""Provider replay protection, durable refund attempts and reconciliation."""

import json
import os
import time

from auth import token

from . import mail, market, tax
from .common import check, field, rows

SCHEMA = """
CREATE TABLE checkout_attempts(key TEXT PRIMARY KEY,order_id TEXT UNIQUE);
CREATE TABLE provider_events(id TEXT PRIMARY KEY,kind TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE refund_attempts(id TEXT PRIMARY KEY,order_id TEXT,amount INTEGER,items TEXT,provider_id TEXT UNIQUE,status TEXT,started INTEGER);
CREATE TABLE reconciliation(order_id TEXT PRIMARY KEY,captured INTEGER,refunded INTEGER,fee INTEGER,net INTEGER,status TEXT,checked TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE payment_environment(mode TEXT PRIMARY KEY)
"""


def bind(db, demo, key):
    mode = "mock" if demo else "live" if key.startswith("sk_live_") else "test"
    if not demo and (
        not key.startswith(("sk_test_", "sk_live_"))
        or (mode == "live" and os.getenv("STRIPE_LIVE_AUTHORIZED") != "1")
    ):
        raise SystemExit("Configure an authorized Stripe mode.")
    previous = db.execute("SELECT mode FROM payment_environment").fetchone()
    if previous and previous[0] != mode:
        raise SystemExit("Use separate Stripe test and production databases.")
    db.execute("INSERT OR IGNORE INTO payment_environment VALUES(?)", (mode,))


def dashboard(db, user, demo, query):
    return {
        "mode": db.execute("SELECT mode FROM payment_environment").fetchone()[0],
        "orders": rows(
            db,
            """SELECT o.id,o.payment,o.total,o.intent,o.session,r.* FROM orders o
        LEFT JOIN reconciliation r ON r.order_id=o.id ORDER BY o.rowid DESC""",
        ),
        "refunds": rows(
            db,
            "SELECT order_id,provider_id,amount,status FROM refund_attempts ORDER BY rowid DESC",
        ),
    }


def change(db, user, demo, data, provider):
    oid = field(data, "id")
    order = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    check(order and order["intent"], "No captured payment.", 409)
    refunded = order["total"] if order["payment"] == "refunded" else returned(db, oid)
    captured = order["total"]
    remote = refunded
    fee = net = None
    if not demo:
        intent = provider(
            "payment_intents/"
            + order["intent"]
            + "?expand[]=latest_charge.balance_transaction"
        )
        check(
            intent["id"] == order["intent"]
            and intent["currency"] == market.currency(db).lower()
            and intent["status"] == "succeeded",
            "Provider status mismatch.",
            409,
        )
        charge = intent["latest_charge"]
        captured = intent["amount_received"]
        remote = charge["amount_refunded"]
        balance = charge.get("balance_transaction")
        if balance and balance["currency"] == market.currency(db).lower():
            fee, net = balance["fee"], balance["net"]
    status = (
        "mock"
        if demo
        else "matched"
        if captured == order["total"] and refunded == remote
        else "mismatch"
    )
    db.execute(
        "INSERT OR REPLACE INTO reconciliation(order_id,captured,refunded,fee,net,status) VALUES(?,?,?,?,?,?)",
        (oid, captured, remote, fee, net, status),
    )
    return oid


def returned(db, oid):
    return db.execute(
        "SELECT coalesce(sum(amount),0) FROM refunds WHERE order_id=?", (oid,)
    ).fetchone()[0]


def refund(db, order, amount, items, demo, provider, adjust):
    oid = order["id"]
    if order["payment"] == "refund pending":
        pending = db.execute(
            "SELECT * FROM refund_attempts WHERE order_id=? AND status='pending'",
            (oid,),
        ).fetchone()
        if not pending:
            check(not demo and order["refund_id"], "Missing refund reference.", 409)
            result = provider("refunds/" + order["refund_id"])
            return apply(db, order, result, adjust)
        key = pending["id"]
    else:
        check(
            amount > 0 and amount <= order["total"] - returned(db, oid),
            "Invalid refund amount.",
            409,
        )
        key = token()
        db.execute(
            "INSERT INTO refund_attempts VALUES(?,?,?,?,NULL,'pending',?)",
            (key, oid, amount, json.dumps(items), int(time.time())),
        )
        db.execute(
            "UPDATE orders SET payment='refund pending',refund_id=NULL WHERE id=?",
            (oid,),
        )
        if not demo:
            # The key survives a process crash or ambiguous provider timeout.
            db.commit()
            db.execute("BEGIN IMMEDIATE")
    attempt = db.execute("SELECT * FROM refund_attempts WHERE id=?", (key,)).fetchone()
    if attempt["status"] != "pending":
        return
    if demo:
        result = {
            "id": "mock_" + key,
            "amount": attempt["amount"],
            "status": "succeeded",
            "currency": market.currency(db).lower(),
            "payment_intent": order["intent"],
        }
    elif attempt["provider_id"]:
        result = provider("refunds/" + attempt["provider_id"])
    else:
        check(
            time.time() - attempt["started"] < 23 * 3600,
            "Reconcile this request with Stripe before retrying.",
            409,
        )
        result = provider(
            "refunds",
            {
                "payment_intent": order["intent"],
                "amount": attempt["amount"],
                "metadata[attempt]": key,
            },
            "refund-" + key,
        )
    apply(db, order, result, adjust, key)


def apply(db, order, result, adjust, key=None):
    oid = order["id"]
    attempt = db.execute(
        "SELECT * FROM refund_attempts WHERE id=? OR provider_id=?", (key, result["id"])
    ).fetchone()
    if attempt and attempt["status"] != "pending":
        return
    if not attempt:
        check(
            order["payment"] == "refund pending" and order["refund_id"] == result["id"],
            "Unmatched refund.",
            409,
        )
    amount = attempt["amount"] if attempt else order["total"] - returned(db, oid)
    check(
        result["payment_intent"] == order["intent"]
        and result["amount"] == amount
        and result["currency"] == market.currency(db).lower(),
        "Refund mismatch.",
        409,
    )
    status = result["status"]
    status = status if status in ("succeeded", "failed", "canceled") else "pending"
    items = json.loads(attempt["items"]) if attempt else {}
    if attempt:
        check(
            attempt["order_id"] == oid
            and attempt["provider_id"] in (None, result["id"]),
            "Refund reference mismatch.",
            409,
        )
        db.execute(
            "UPDATE refund_attempts SET status=?,provider_id=? WHERE id=?",
            (status, result["id"], attempt["id"]),
        )
    state = order["state"]
    payment = "refund pending" if status == "pending" else "paid"
    event = "Refund " + status
    if status == "succeeded":
        if amount + returned(db, oid) == order["total"]:
            payment = state = "refunded"
        reason = "Remaining balance refunded"
        event = "Refunded"
        if items:
            db.execute(
                "INSERT INTO refunds(order_id,amount,items) VALUES(?,?,?)",
                (oid, amount, json.dumps(items)),
            )
            line = json.loads(order["items"])[items["line"]]
            if items["restock"]:
                adjust(db, line["variant"], items["qty"], "Partial return " + oid)
            event = "Partial refund issued"
            reason = f"{items['qty']} x {line['name']}"
        tax.document(db, oid, amount, reason)
        db.execute("DELETE FROM reconciliation WHERE order_id=?", (oid,))
        mail.notify(db, oid, event, amount=amount)
    db.execute(
        "UPDATE orders SET refund_id=?,payment=?,state=? WHERE id=?",
        (result["id"], payment, state, oid),
    )
    db.execute(
        "INSERT INTO records(order_id,event,detail) VALUES(?,?,?)",
        (oid, event, result["id"]),
    )
