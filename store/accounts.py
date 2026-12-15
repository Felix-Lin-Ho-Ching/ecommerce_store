"""One-time account actions. Verification precedes password selection."""

import hmac
import os
import re
import secrets
import time

from auth import password_hash, token, token_verifier

from . import mail, market
from .common import address, check, field, number, rows

SCHEMA = """
CREATE TABLE challenges(id TEXT PRIMARY KEY,email TEXT NOT NULL,kind TEXT NOT NULL,expires INTEGER NOT NULL,UNIQUE(email,kind));
CREATE TABLE demo_key(secret TEXT);
INSERT INTO demo_key SELECT hex(randomblob(32)) FROM instance_mode WHERE mode='demo';
CREATE TABLE profiles(user_id INTEGER PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE addresses(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL,street TEXT,suburb TEXT,state TEXT,postcode TEXT);
CREATE TABLE throttle(bucket TEXT PRIMARY KEY,expires INTEGER,hits INTEGER)
"""


def limit(db, bucket, maximum, window=600):
    # Persist even denied attempts independently of the subsequent business transaction.
    now = int(time.time())
    db.execute("DELETE FROM throttle WHERE expires<=?", (now,))
    db.execute("DELETE FROM challenges WHERE expires<=?", (now,))
    count = db.execute(
        """INSERT INTO throttle VALUES(?,?,1) ON CONFLICT(bucket)
                     DO UPDATE SET hits=hits+1 RETURNING hits""",
        (token_verifier(bucket), now + window),
    ).fetchone()[0]
    db.commit()
    check(count <= maximum, "Too many attempts. Please try again later.", 429)


def signed(db, demo, key):
    secret = (
        db.execute("SELECT secret FROM demo_key").fetchone()[0]
        if demo
        else os.getenv("ACCOUNT_SECRET", "")
    )
    check(len(secret) >= 32, "Account services are unavailable.", 503)
    return key + "." + hmac.digest(secret.encode(), key.encode(), "sha256").hex()


def receipt_code(db, demo, order):
    key = "guest-receipt:" + order["id"] + ":" + order["tracking"]
    return signed(db, demo, key).rsplit(".", 1)[1][:32]


def claim_receipt(db, user, data, demo):
    check(user and user["role"] == "customer", "Customer sign-in required.", 403)
    code = field(data, "code", 32)
    order = db.execute(
        """SELECT o.id,o.tracking FROM orders o JOIN guest_receipts r ON r.order_id=o.id
           WHERE o.id=? AND o.email=? AND o.customer_id IS NULL AND r.issued>?""",
        (field(data, "order"), user["email"], int(time.time()) - 30 * 86400),
    ).fetchone()
    check(
        order
        and code.isascii()
        and hmac.compare_digest(code, receipt_code(db, demo, order)),
        "Check your receipt, account email and claim code. Codes expire after 30 days.",
        409,
    )
    db.execute("UPDATE orders SET customer_id=? WHERE id=?", (user["id"], order["id"]))
    db.execute("DELETE FROM guest_receipts WHERE order_id=?", (order["id"],))
    db.execute(
        "INSERT INTO records(order_id,event) VALUES(?,?)",
        (order["id"], "Guest receipt claimed"),
    )
    return {"ok": True}


def issue(db, email, kind):
    key = token()
    db.execute(
        "INSERT OR REPLACE INTO challenges VALUES(?,?,?,?)",
        (key, email, kind, int(time.time()) + 1800),
    )
    mail.enqueue(db, kind, email, challenge=key)


def request(db, demo, data):
    email = address(data, demo)
    kind = field(data, "action")
    check(kind in ("verify", "reset"))
    if not demo:
        check(
            mail.configured() and len(os.getenv("ACCOUNT_SECRET", "")) >= 32,
            "Account services are unavailable.",
            503,
        )
    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if (
        user
        and db.execute(
            "SELECT 1 FROM employees WHERE user_id=? AND active=0", (user["id"],)
        ).fetchone()
    ):
        return {"ok": True}
    if (kind == "verify" and not user) or (
        kind == "reset"
        and user
        and (
            user["hash"]
            or db.execute(
                "SELECT 1 FROM recovered_customers WHERE user_id=?", (user["id"],)
            ).fetchone()
        )
    ):
        issue(db, email, kind)
    return {"ok": True}


def consume(db, demo, data):
    link = field(data, "link")
    key = link.partition(".")[0]
    check(
        link.isascii() and hmac.compare_digest(signed(db, demo, key), link),
        "Invalid link.",
        403,
    )
    row = db.execute(
        "SELECT * FROM challenges WHERE id=? AND expires>?", (key, int(time.time()))
    ).fetchone()
    check(row, "Expired or already used link.", 403)
    email = row["email"]
    password = data.get("password")
    check(
        isinstance(password, str)
        and 12 <= len(password) <= 128
        and password == password.strip(),
        "Enter 12 to 128 characters without leading or trailing spaces.",
    )
    salt = secrets.token_hex(16)
    digest = password_hash(password, salt)
    if row["kind"] == "verify":
        check(
            db.execute(
                "INSERT OR IGNORE INTO users(email,role,salt,hash) VALUES(?,'customer',?,?)",
                (email, salt, digest),
            ).rowcount,
            "Account already registered.",
            409,
        )
    else:
        if row["kind"] == "invite":
            check(
                db.execute(
                    "UPDATE users SET salt=?,hash=? WHERE email=? AND hash IS NULL AND id IN (SELECT user_id FROM employees WHERE active=1)",
                    (salt, digest, email),
                ).rowcount
            )
            db.execute(
                "INSERT INTO admin_audit(actor,action,target) VALUES(?,'Invitation accepted','staff')",
                (email,),
            )
        else:
            check(row["kind"] == "reset")
            check(
                db.execute(
                    "UPDATE users SET salt=?,hash=? WHERE email=? AND (hash IS NOT NULL OR id IN (SELECT user_id FROM recovered_customers))",
                    (salt, digest, email),
                ).rowcount
            )
        db.execute(
            "DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE email=?)",
            (email,),
        )
    db.execute(
        "DELETE FROM recovered_customers WHERE user_id=(SELECT id FROM users WHERE email=?)",
        (email,),
    )
    db.execute("DELETE FROM challenges WHERE email=?", (email,))
    db.execute("DELETE FROM signup_invites WHERE email=?", (email,))
    return {"ok": True}


def profile(db, user, data=None):
    check(user and user["role"] == "customer", "Customer sign-in required.", 403)
    uid = user["id"]
    if data is None:
        name = db.execute(
            "SELECT name FROM profiles WHERE user_id=?", (uid,)
        ).fetchone()
        return {
            "name": name[0] if name else "",
            "addresses": rows(
                db,
                "SELECT id,street,suburb,state,postcode FROM addresses WHERE user_id=?",
                (uid,),
            ),
        }
    action = field(data, "action")
    if action == "name":
        db.execute(
            "INSERT OR REPLACE INTO profiles VALUES(?,?)", (uid, field(data, "name"))
        )
    elif action == "address":
        state = field(data, "state").upper()
        us = market.currency(db) == "USD"
        postcode = (
            market.location(data)["postcode"] if us else field(data, "postcode", 4)
        )
        check(
            us
            or state in ["NSW", "VIC", "TAS", "QLD", "ACT", "NT", "SA", "WA"]
            and re.fullmatch("[0-9]{4}", postcode),
            "Check state and postcode.",
        )
        check(
            db.execute(
                "SELECT count(*) FROM addresses WHERE user_id=?", (uid,)
            ).fetchone()[0]
            < 20,
            "Address book full.",
        )
        db.execute(
            "INSERT INTO addresses(user_id,street,suburb,state,postcode) VALUES(?,?,?,?,?)",
            (uid, field(data, "street"), field(data, "suburb"), state, postcode),
        )
    elif action == "remove":
        check(
            db.execute(
                "DELETE FROM addresses WHERE user_id=? AND id=?",
                (uid, number(data, "id")),
            ).rowcount,
            "Address unavailable.",
            404,
        )
    elif action == "delete":
        row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        check(
            hmac.compare_digest(
                password_hash(field(data, "password", 128), row["salt"]), row["hash"]
            ),
            "Incorrect password.",
            403,
        )
        for table in ("wishes", "watches", "reminders", "reviews"):
            db.execute(f"DELETE FROM {table} WHERE customer=?", (user["id"],))
        key = "customer:" + str(user["id"])
        db.execute("DELETE FROM baskets WHERE owner=?", (key,))
        db.execute("DELETE FROM basket_orders WHERE owner=?", (key,))
        db.execute("DELETE FROM basket_reviews WHERE owner=?", (key,))
        for table in ("profiles", "addresses", "sessions"):
            db.execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
        from .marketing import remove

        remove(db, row["email"])
        for table in ("challenges", "signup_invites"):
            db.execute(f"DELETE FROM {table} WHERE email=?", (row["email"],))
        db.execute(
            "DELETE FROM outbox WHERE recipient=? AND kind IN ('verify','reset')",
            (row["email"],),
        )
        # Keep a non-login tombstone for support so a later reply cannot be
        # emailed to a recycled address. Do not turn these into guest claims.
        db.execute(
            """UPDATE cases SET customer_id=? WHERE oid IN
                       (SELECT id FROM orders WHERE customer_id=?)""",
            (uid, uid),
        )
        db.execute("UPDATE orders SET customer_id=NULL WHERE customer_id=?", (uid,))
        db.execute(
            "UPDATE users SET salt=NULL,hash=NULL,email=NULL,role='deleted' WHERE id=?",
            (uid,),
        )
    else:
        check(False)
    return {"ok": True}
