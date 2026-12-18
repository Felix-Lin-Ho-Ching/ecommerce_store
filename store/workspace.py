"""Scoped operational tools shared by the store owner and delegated staff."""

import base64
import hmac
import json
import os
import re
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from . import (
    carrier,
    desk,
    eligibility,
    finance,
    mail,
    market,
    marketing,
    parcels,
    supply,
)
from .common import address, check, field, number, rows

MODULES = ("readiness", "studio", "supply", "dispatch", "care", "growth", "books")
DELEGATE = MODULES[1:]


def permissions(db, user):
    if user and user["role"] == "admin":
        return list(MODULES)
    if user and user["role"] == "staff":
        record = db.execute(
            "SELECT permissions FROM permission_sets WHERE staff=?", (user["id"],)
        ).fetchone()
        if record:
            return [x for x in json.loads(record[0]) if x in DELEGATE]
    return []


def keyring():
    raw = json.loads(os.getenv("STAFF_TOTP_KEYS_JSON", "{}"))
    check(isinstance(raw, dict), "Check staff configuration.", 503)
    return raw


def verify_staff(db, row, email, data):
    if row["role"] not in ("staff", "admin", "driver"):
        return
    secret = keyring().get(email)
    if not secret and os.getenv("STAFF_MFA_REQUIRED") != "1":
        return
    check(
        secret and isinstance(secret, str) and re.fullmatch("[A-Z2-7]{32}", secret),
        "Ask the store operator to provision your authenticator.",
        403,
    )
    typed = field(data, "otp", 6, True)
    check(
        re.fullmatch("[0-9]{6}", typed), "Enter your current authenticator code.", 401
    )
    key = base64.b32decode(secret)
    for step in (int(time.time()) // 30, int(time.time()) // 30 - 1):
        digest = hmac.digest(key, step.to_bytes(8, "big"), "sha1")
        offset = digest[-1] & 15
        value = (
            int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
        ) % 1000000
        if hmac.compare_digest(str(value).zfill(6), typed):
            check(
                db.execute(
                    """INSERT INTO second_factor VALUES(?,?)
                ON CONFLICT(staff) DO UPDATE SET step=excluded.step WHERE second_factor.step<excluded.step""",
                    (row["id"], step),
                ).rowcount,
                "Wait for a new authenticator code.",
                401,
            )
            return
    check(False, "Invalid authenticator code.", 401)


def launch_requirements(db, demo, setup):
    import cms

    published = cms.pages(cms.applied(db, demo))
    approved = {p["type"] for p in published.values() if p["approved"]}
    missing = sorted({"privacy", "terms", "shipping", "returns"} - approved)
    valid_until = setup.get("insurance", "")
    today = datetime.now(UTC).date().isoformat()
    checks = [
        (
            "Published and approved policies",
            "pages",
            not missing and setup.get("policies") == "yes",
        ),
        ("Product liability coverage confirmed", "readiness", valid_until >= today),
        (
            "Tax registrations and rates reviewed",
            "readiness",
            setup.get("taxReview") == "yes",
        ),
        (
            "Provider and fulfillment approval confirmed",
            "readiness",
            setup.get("providers") == "yes",
        ),
    ]
    return checks, missing


def require_live_sales(db):
    setup = dict(db.execute("SELECT key,value FROM settings"))
    checks, _ = launch_requirements(db, False, setup)
    check(
        all(ok for _, _, ok in checks),
        "Online purchases are temporarily unavailable.",
        409,
    )


def readiness(db, demo):
    setup = dict(db.execute("SELECT key,value FROM settings"))
    usa = market.currency(db) == "USD"
    rules = eligibility.reviews(db) if usa else {}
    missing_tax = market.uncovered_states(db) if usa else []
    extra, missing_pages = (
        launch_requirements(db, demo, setup)
        if usa
        else ([("Merchant policy review", "pages", setup.get("policies") == "yes")], [])
    )
    listing = supply.listings(db, demo)
    live = {p["id"]: p for p in listing["products"] if p["active"]}
    options = []
    for v in listing["variants"]:
        if not v["active"] or v["product_id"] not in live:
            continue
        p = live[v["product_id"]]
        issues = [
            label
            for label, ok in [
                ("Photo", p["image"]),
                ("Rights", p["rights"]),
                ("Stock", v["stock"] or v["units"]),
                ("Cost", v["cost"] is not None),
                ("Approval", parcels.approved([v], False)),
                (
                    "Product review",
                    not usa or eligibility.permitted(rules.get(v["id"]), False),
                ),
            ]
            if not ok
        ]
        options.append({"sku": v["sku"], "name": p["name"], "issues": issues})
    checks = [
        (
            "Business details",
            "market",
            not usa or bool(market.profile(db).get("company")),
        ),
        (
            "Listings and SKU checks",
            "studio",
            bool(options) and all(not v["issues"] for v in options),
        ),
        ("Shipping zones", "market", not usa or bool(market.zones(db))),
        (
            "Tax coverage",
            "tax",
            not usa or (market.zones(db) and not missing_tax),
        ),
        *extra,
        (
            "Verified offsite copy within 26 hours",
            "readiness",
            os.getenv("OFFSITE_BACKUP_DIR")
            and db.execute(
                "SELECT 1 FROM automation WHERE id='Offsite backup' AND last>unixepoch()-93600"
            ).fetchone(),
        ),
        ("Email delivery setup", "mail", not demo and mail.configured()),
        (
            "Staff second factor",
            "readiness",
            all(
                r[0] in keyring()
                for r in db.execute(
                    "SELECT email FROM users WHERE role IN ('admin','driver','staff') AND hash IS NOT NULL"
                )
            ),
        ),
        (
            "Backup within 26 hours",
            "readiness",
            db.execute(
                "SELECT 1 FROM maintenance WHERE failed=0 AND unixepoch(backup)>unixepoch()-93600"
            ).fetchone(),
        ),
        (
            "Worker heartbeat",
            "readiness",
            db.execute(
                "SELECT 1 FROM automation WHERE id='jobs' AND last>unixepoch()-180"
            ).fetchone(),
        ),
    ]
    tasks = []
    for label, section, sql in [
        (
            "Low stock",
            "supply",
            "SELECT count(*) FROM variants v LEFT JOIN merchandising m ON v.id=m.variant WHERE v.active=1 AND v.stock<=coalesce(m.threshold,5)",
        ),
        ("Waiting for stock", "supply", "SELECT count(*) FROM owed"),
        (
            "Late dispatch",
            "dispatch",
            "SELECT count(*) FROM orders JOIN promises ON orders.id=oid WHERE due<date('now') AND payment='paid' AND state IN ('processing','assigned','prepared','packing')",
        ),
        (
            "Paid cancellations",
            "orders",
            "SELECT count(*) FROM orders WHERE payment='paid' AND state='cancelled'",
        ),
        (
            "Open cases",
            "care",
            "SELECT count(*) FROM cases WHERE state NOT IN ('Closed','Replaced','Declined')",
        ),
        ("Failed mail", "mail", "SELECT count(*) FROM outbox WHERE status='failed'"),
        (
            "Reviews to approve",
            "growth",
            "SELECT count(*) FROM reviews WHERE status='Pending'",
        ),
    ]:
        tasks.append([label, section, db.execute(sql).fetchone()[0]])
    return {
        "demo": demo,
        "checks": [[title, tab, bool(ok)] for title, tab, ok in checks],
        "options": options,
        "tasks": tasks,
        "actions": rows(db, "SELECT * FROM automation"),
        "days": desk.days(db),
        "earliest": int(setup.get("earliest", "0")),
        "latest": int(setup.get("latest", "0")),
        "policies": setup.get("policies", "no"),
        "missingPolicies": missing_pages,
        "missingTax": missing_tax,
        "taxReview": setup.get("taxReview") == "yes",
        "providers": setup.get("providers") == "yes",
        "insurance": setup.get("insurance", ""),
        "staff": rows(
            db,
            "SELECT u.id,u.email,p.permissions FROM users u LEFT JOIN permission_sets p ON u.id=p.staff WHERE role='staff'",
        ),
        "modules": DELEGATE,
    }


def configure(db, data):
    if field(data, "action") == "permissions":
        uid = number(data, "staff")
        check(
            db.execute(
                "SELECT 1 FROM users WHERE id=? AND role='staff'", (uid,)
            ).fetchone()
        )
        granted = [m for m in DELEGATE if data.get(m) == "on"]
        db.execute(
            "INSERT OR REPLACE INTO permission_sets VALUES(?,?)",
            (uid, json.dumps(granted)),
        )
        db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        return uid
    check(data["action"] == "setup")
    insurance = field(data, "insurance", 10, optional=True)
    if insurance:
        date = datetime.strptime(insurance, "%Y-%m-%d").date()
        check(date.isoformat() == insurance, "Enter a valid coverage date.")
    first = number(data, "earliest", 0, 90) if "earliest" in data else 0
    last = number(data, "latest", 0, 90) if "latest" in data else 0
    check(
        (first == last == 0) or 0 < first <= last,
        "Choose a valid transit range or set both values to zero.",
    )
    db.executemany(
        "INSERT OR REPLACE INTO settings VALUES(?,?)",
        [
            ("dispatch_days", str(number(data, "days", 1, 90))),
            ("earliest", str(first)),
            ("latest", str(last)),
            ("policies", "yes" if data.get("policies") == "on" else "no"),
            ("taxReview", "yes" if data.get("taxReview") == "on" else "no"),
            ("providers", "yes" if data.get("providers") == "on" else "no"),
            ("insurance", insurance),
        ],
    )
    return "store"


def journal(documents, expenses, payouts, currency):
    entries = []

    def post(ref, day, account, cents):
        if cents:
            entries.append(
                {
                    "reference": ref,
                    "date": day,
                    "account": account,
                    "currency": currency,
                    "debit_cents": max(cents, 0),
                    "credit_cents": max(-cents, 0),
                }
            )

    for doc in documents:
        ref = doc["kind"] + "-" + str(doc["row_id"])
        day = doc["local_date"]
        sign = -1 if doc["kind"] == "CN" else 1
        post(ref, day, "Clearing", sign * doc["amount"])
        post(ref, day, "Sales", sign * (doc["tax"] - doc["amount"]))
        post(ref, day, "Tax payable", -sign * doc["tax"])
    for expense in expenses:
        ref = "Expense-" + str(expense["id"])
        post(ref, expense["local_date"], expense["category"], expense["amount"])
        post(ref, expense["local_date"], "Cash", -expense["amount"])
    for payout in payouts:
        ref = "Deposit-" + str(payout["id"])
        post(ref, payout["date"], "Cash", payout["paid"])
        post(ref, payout["date"], "Fees", payout["fees"])
        post(ref, payout["date"], "Clearing", -payout["paid"] - payout["fees"])
    return entries


def dashboard(db, user, demo, name, query):
    if name == "readiness":
        return readiness(db, demo)
    if name == "studio":
        return supply.listings(db, demo)
    if name == "supply":
        return supply.dashboard(db, demo)
    if name == "care":
        return desk.care(db, query)
    if name == "dispatch":
        return desk.shipping(db, query) | {
            "carrier": "Carrier mode · " + carrier.mode(demo)
        }
    if name == "growth":
        return {
            "reviews": rows(
                db,
                "SELECT r.*,p.name FROM reviews r JOIN products p ON p.id=r.product ORDER BY created DESC LIMIT 250",
            ),
            "deals": rows(db, "SELECT * FROM promotions"),
            "variants": rows(db, "SELECT id,sku FROM variants"),
            "funnel": rows(
                db,
                "SELECT event,sum(hits) AS total FROM funnel WHERE day>=date('now','-29 days') GROUP BY event",
            ),
            "customers": rows(
                db,
                """SELECT u.id,count(o.id) AS orders,coalesce(sum(total),0) AS value
                FROM users u LEFT JOIN orders o ON o.customer_id=u.id AND o.payment='paid'
                WHERE role='customer' GROUP BY u.id ORDER BY value DESC LIMIT 500""",
            ),
            "suppressed": rows(db, "SELECT * FROM suppression"),
            "credit": rows(
                db,
                "SELECT customer,sum(amount) AS balance FROM spend_credits GROUP BY customer",
            ),
        }
    report = finance.dashboard(db, user, demo, query)
    zone = ZoneInfo(report["timezone"])
    bounds = finance.utc_bounds(report["start"], report["end"], zone)
    expenses = rows(
        db,
        "SELECT * FROM expenses WHERE created>=? AND created<? ORDER BY id DESC",
        bounds,
    )
    documents = rows(
        db,
        """SELECT rowid AS row_id,order_id,kind,amount,tax,created FROM documents
            WHERE created>=? AND created<? ORDER BY created""",
        bounds,
    )
    for entry in expenses + documents:
        entry["local_date"] = (
            datetime.fromisoformat(entry["created"])
            .replace(tzinfo=UTC)
            .astimezone(zone)
            .date()
            .isoformat()
        )
    payouts = rows(
        db,
        "SELECT * FROM disbursements WHERE date BETWEEN ? AND ?",
        (report["start"], report["end"]),
    )
    total = sum(r["amount"] for r in expenses)
    fees = sum(r["fees"] for r in payouts)
    gross = report["totals"]["Estimated gross profit"]
    return {
        "expenses": expenses,
        "payouts": payouts,
        "start": report["start"],
        "end": report["end"],
        "revenue": report["totals"]["Net revenue ex tax"],
        "gross": gross,
        "total": total,
        "fees": fees,
        "result": None if gross is None else gross - total - fees,
        "documents": documents,
        "journal": journal(documents, expenses, payouts, report["currency"]),
    }


def promotion(db, code, lines, subtotal, shipping):
    deal = db.execute("SELECT * FROM promotions WHERE code=?", (code,)).fetchone()
    if not deal:
        return None
    check(
        deal["starts"] <= int(time.time()) < deal["ends"]
        and subtotal >= deal["minimum"],
        "Promotion is outside its dates or minimum spend.",
    )
    if deal["kind"] == "Shipping":
        return (0, 0)
    line = next((l for l in lines if l["variant"] == deal["variant"]), None)
    if line is None:
        check(False, "Add two or more eligible items.")
        return None
    check(line["qty"] >= 2, "Add two or more eligible items.")
    return (line["price"] * (line["qty"] // 2), shipping)


def growth(db, user, demo, data):
    action = field(data, "action")
    if action == "moderate":
        state = field(data, "status")
        check(state in ("Published", "Hidden"))
        check(
            db.execute(
                "UPDATE reviews SET status=? WHERE customer=? AND product=?",
                (state, number(data, "customer"), field(data, "product")),
            ).rowcount
        )
        return data["product"]
    if action == "suppress":
        email = address(data, demo)
        db.execute(
            "INSERT OR REPLACE INTO suppression(email,reason) VALUES(?,?)",
            (email, field(data, "reason")),
        )
        marketing.remove(db, email)
        return "Contact suppressed"
    if action == "campaign":
        return marketing.change(db, user, demo, data)
    if action == "gift":
        from auth import token, token_verifier

        check(user["role"] == "admin", "Administrator required.", 403)
        code = token()
        email = address(data, demo)
        amount = number(data, "amount", 1, 100000)
        db.execute(
            "INSERT INTO gift_codes(digest,email,amount) VALUES(?,?,?)",
            (token_verifier(code), email, amount),
        )
        desk.message(
            db,
            email,
            "A promotional gift voucher is available. Sign in with this email and open Saved items and notifications to claim your voucher. Keep the code private.\n"
            + code,
        )
        return "Promotional voucher"
    if action == "credit":
        check(user["role"] == "admin", "Administrator required.", 403)
        uid = number(data, "customer")
        check(
            db.execute(
                "SELECT 1 FROM users WHERE id=? AND role='customer'", (uid,)
            ).fetchone()
        )
        db.execute(
            "INSERT INTO spend_credits(customer,amount,reason) VALUES(?,?,?)",
            (uid, number(data, "amount", 1, 100000), field(data, "reason")),
        )
        return uid
    code = field(data, "code", 24).upper()
    check(re.fullmatch(r"[A-Z0-9-]{2,24}", code), "Use letters, digits and hyphens.")
    if action == "end":
        db.execute("DELETE FROM promotions WHERE code=?", (code,))
        return code
    kind = field(data, "kind")
    check(
        action == "deal"
        and kind in ("Shipping", "Pairs")
        and not db.execute("SELECT 1 FROM coupons WHERE code=?", (code,)).fetchone(),
        "Choose an unused promotion code.",
    )
    vid = supply.variant(db, data)["id"] if kind == "Pairs" else ""
    now = int(time.time())
    db.execute(
        "INSERT OR REPLACE INTO promotions VALUES(?,?,?,?,?,?)",
        (
            code,
            kind,
            number(data, "minimum", 0, 10000000),
            vid,
            now,
            now + 86400 * number(data, "days", 1, 365),
        ),
    )
    return code


def change(db, user, demo, name, data):
    if name == "readiness":
        return configure(db, data)
    if name == "studio":
        return supply.studio(db, user, demo, data)
    if name == "supply":
        return supply.change(db, data)
    if name == "care":
        return desk.service(db, user, demo, data)
    if name == "dispatch":
        if data.get("action") in ("rates", "track", "label", "reconcile_label"):
            return carrier.change(db, user, demo, data)
        return desk.dispatch(db, user, demo, data)
    if name == "growth":
        return growth(db, user, demo, data)
    if field(data, "action") == "expense":
        return db.execute(
            "INSERT INTO expenses(category,amount,note) VALUES(?,?,?)",
            (
                field(data, "category"),
                number(data, "amount", 1, 100000000),
                field(data, "note", 300),
            ),
        ).lastrowid
    check(data["action"] == "settle")
    when = datetime.strptime(field(data, "date", 10), "%Y-%m-%d").date()
    receipt = db.execute(
        "INSERT OR IGNORE INTO disbursements(reference,paid,fees,date) VALUES(?,?,?,?)",
        (
            field(data, "reference"),
            number(data, "paid", 0, 1000000000),
            number(data, "fees", 0, 10000000),
            when.isoformat(),
        ),
    )
    check(receipt.rowcount, "This settlement is already recorded.", 409)
    return receipt.lastrowid
