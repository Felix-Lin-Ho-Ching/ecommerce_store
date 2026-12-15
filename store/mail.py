"""Transactional outbox. An accepted SMTP message is not proof of inbox delivery."""

import json
import logging
import os
import re
import smtplib
import ssl
import time
from contextlib import closing
from email.message import EmailMessage

from . import market
from .common import check, field, number, rows, valid

SCHEMA = """
CREATE TABLE email_templates(kind TEXT PRIMARY KEY, subject TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE outbox(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, recipient TEXT NOT NULL, payload TEXT NOT NULL,
 status TEXT DEFAULT 'queued', attempts INTEGER DEFAULT 0, due INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX mail_ready ON outbox(status,due)
"""
TEMPLATES = {
    "service": ("Customer service update", "{detail}"),
    "restock": ("Back in stock", "{detail}"),
    "alert": ("Store needs attention", "{detail}"),
    "support": ("Message received", "Your support reference is {detail}."),
    "verify": ("Verify your email", "Finish creating your account within 30 minutes."),
    "reset": (
        "Password reset",
        "Choose a new password within 30 minutes. Ignore this message if you did not request it.",
    ),
    "invite": ("Staff invitation", "Set your staff password within 30 minutes."),
    "order": (
        "Order {order} received",
        "Your order total is {amount}. Payment is awaiting confirmation.",
    ),
    "receipt": ("Payment for {order}", "We received your payment of {amount}."),
    "shipment": ("Shipment for {order}", "Your order is on its way. {detail}"),
    "delivery": (
        "Delivery update for {order}",
        "Delivery status for {order} is {detail}.",
    ),
    "cancel": ("Order update for {order}", "{detail}"),
    "refund": ("Refund for {order}", "We issued a refund of {amount}."),
}
EVENTS = {
    "Order created": "order",
    "Payment confirmed": "receipt",
    "Out for delivery": "shipment",
    "Shipped": "shipment",
    "Delivered": "delivery",
    "Delivery failed": "delivery",
    "Test checkout cancelled": "cancel",
    "Checkout failed": "cancel",
    "Checkout expired": "cancel",
    "Checkout setup failed": "cancel",
    "Refunded": "refund",
    "Partial refund issued": "refund",
    "Return requested": "delivery",
}


def enqueue(db, kind, email, **values):
    if valid(email):
        db.execute(
            "INSERT INTO outbox(kind,recipient,payload) VALUES(?,?,?)",
            (kind, email, json.dumps(values)),
        )


def notify(db, oid, event, detail="", amount=None):
    if kind := EVENTS.get(event):
        order = db.execute(
            "SELECT email,total FROM orders WHERE id=?", (oid,)
        ).fetchone()
        if order:
            value = order["total"] if amount is None else amount
            enqueue(
                db,
                kind,
                order["email"],
                order=oid,
                amount=f"{market.currency(db)} {value / 100:.2f}",
                detail=detail if event == "Shipped" else event,
            )


def templates(db):
    return TEMPLATES | {
        r["kind"]: (r["subject"], r["body"])
        for r in db.execute("SELECT * FROM email_templates")
    }


def dashboard(db, user, demo, query):
    return {
        "templates": templates(db),
        "provider": "Local mock" if demo else "SMTP" if configured() else "Paused",
        "messages": rows(
            db,
            "SELECT id,kind,status,attempts,updated FROM outbox ORDER BY id DESC LIMIT 200",
        ),
    }


def change(db, user, demo, data):
    if data.get("action") == "retry":
        key = number(data, "id")
        check(
            db.execute(
                "UPDATE outbox SET status='queued',due=0,attempts=0 WHERE id=? AND status='failed'",
                (key,),
            ).rowcount,
            "Message cannot be retried.",
            409,
        )
        return key
    kind = field(data, "kind")
    check(kind in TEMPLATES)
    subject = field(data, "subject")
    body = field(data, "body", 4000)
    check(
        "\n" not in subject
        and not re.search(
            r"[{}]", re.sub(r"\{(order|amount|detail)\}", "", subject + body)
        ),
        "Check template variables.",
    )
    db.execute(
        "INSERT OR REPLACE INTO email_templates VALUES(?,?,?)", (kind, subject, body)
    )
    return kind


def configured():
    return all(
        os.getenv("MAIL_" + name) for name in ("HOST", "USER", "PASSWORD", "FROM")
    ) and valid(os.getenv("MAIL_FROM"))


def deliver(msg):
    with smtplib.SMTP_SSL(
        os.environ["MAIL_HOST"],
        int(os.getenv("MAIL_PORT", "465")),
        timeout=12,
        context=ssl.create_default_context(),
    ) as smtp:
        smtp.login(os.environ["MAIL_USER"], os.environ["MAIL_PASSWORD"])
        smtp.send_message(msg)


def compose(db, row, demo, base):
    if db.execute(
        "SELECT 1 FROM suppression WHERE email=?", (row["recipient"],)
    ).fetchone():
        return None
    values = json.loads(row["payload"])
    if (
        "reminder" in values
        and not db.execute(
            "SELECT 1 FROM reminders WHERE customer=? AND enabled=1",
            (values["reminder"],),
        ).fetchone()
    ):
        return None
    if "consent" in values:
        from .marketing import content

        campaign = content(db, row, demo, base, values)
        if not campaign:
            return None
        subject, body = campaign
    else:
        subject, body = templates(db)[row["kind"]]

    def fill(text):
        return re.sub(
            r"\{(order|amount|detail)\}", lambda m: values.get(m[1], ""), text
        )

    msg = EmailMessage()
    msg["From"] = "mail@local.test" if demo else os.environ["MAIL_FROM"]
    msg["To"] = row["recipient"]
    msg["Subject"] = " ".join(fill(subject).splitlines())
    content = fill(body)
    if row["kind"] == "receipt":
        from .accounts import receipt_code

        order = db.execute(
            """SELECT o.id,o.tracking FROM orders o JOIN guest_receipts g ON g.order_id=o.id
               WHERE o.id=? AND o.email=? AND o.customer_id IS NULL AND g.issued>?""",
            (values["order"], row["recipient"], int(time.time()) - 30 * 86400),
        ).fetchone()
        if order:
            content += (
                "\n\nPrivate tracking link for "
                + order["id"]
                + "\n"
                + base
                + "/tracking?token="
                + order["tracking"]
                + "\n\nTo access invoices, sign in with this email and select Claim guest order. "
                "Keep this one-time code private. It expires 30 days after payment.\n"
                + receipt_code(db, demo, order)
            )
    if "challenge" in values:
        from .accounts import signed

        if not db.execute(
            "SELECT 1 FROM challenges WHERE id=? AND email=? AND expires>?",
            (values["challenge"], row["recipient"], int(time.time())),
        ).fetchone():
            return None
        content += "\n\n" + base + "/#access=" + signed(db, demo, values["challenge"])
    msg.set_content(content)
    return msg


def process(connect, demo, base, send=None):
    now = int(time.time())
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM outbox WHERE status IN ('queued','sending') AND due<=? ORDER BY due,id LIMIT 1",
            (now,),
        ).fetchone()
        if not row:
            return False
        attempt = row["attempts"] + 1
        db.execute(
            "UPDATE outbox SET status='sending',attempts=?,due=? WHERE id=?",
            (attempt, now + 180, row["id"]),
        )
        db.commit()
        try:
            msg = compose(db, row, demo, base)
            if msg is None:
                db.execute(
                    "UPDATE outbox SET status='suppressed' WHERE id=?", (row["id"],)
                )
                return True
            if send:
                send(msg)
            elif not demo:
                deliver(msg)
            status = "mock" if demo else "accepted"
        except Exception:  # noqa: BLE001 - never log message data or provider errors
            status = "failed" if attempt >= 5 else "queued"
        db.execute(
            """UPDATE outbox SET status=?,due=?,updated=CURRENT_TIMESTAMP WHERE id=? AND status='sending' AND attempts=?""",
            (status, now + 30 * 2 ** min(attempt, 5), row["id"], attempt),
        )
        return True


def run(connect, demo, base, stop):
    if not demo and not configured():
        return
    delay = 2.0
    while not stop.wait(delay):
        delay = 2.0
        try:
            if process(connect, demo, base):
                delay = 0.1
        except Exception:  # noqa: BLE001 - never log message data or provider errors
            logging.getLogger(__name__).error("Email queue unavailable")
