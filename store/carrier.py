"""Opt-in US parcel labels. A timed-out purchase stays locked for reconciliation."""

import http.client
import json
import os
import re
import secrets
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from . import eligibility, market, parcels, payments
from .common import Invalid, check, field, number


def mode(demo):
    token = os.getenv("SHIPPO_TOKEN", "")
    if demo:
        return (
            "Simulation"
            if not token
            else "Test"
            if token.startswith("shippo_test_")
            else "Disabled"
        )
    return (
        "Live"
        if os.getenv("SHIPPO_LIVE") == "1" and token.startswith("shippo_live_")
        else "Disabled"
    )


def request(path, payload=None):
    conn = http.client.HTTPSConnection("api.goshippo.com", timeout=8)
    try:
        conn.request(
            "GET" if payload is None else "POST",
            path,
            None if payload is None else json.dumps(payload),
            {
                "Authorization": "ShippoToken " + os.environ["SHIPPO_TOKEN"],
                "Content-Type": "application/json",
            },
        )
        reply = conn.getresponse()
        check(
            200 <= reply.status < 300,
            "Carrier request declined. Check the provider dashboard.",
            409,
        )
        data = json.loads(reply.read(2_000_000))
        check(isinstance(data, dict), "Unexpected carrier response.", 502)
        return data
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise Invalid(
            "No confirmed carrier response. Reconcile any purchase in the provider dashboard.",
            502,
        ) from exc
    finally:
        conn.close()


def eligible(db, oid, kind):
    o = db.execute(
        "SELECT * FROM orders WHERE id=? AND method='parcel' AND payment='paid'", (oid,)
    ).fetchone()
    check(
        o and not payments.held(db, o["intent"]),
        "Check the payment and order status.",
        409,
    )
    if kind == "return":
        check(
            o["state"] == "delivered"
            and db.execute(
                """SELECT 1 FROM cases WHERE oid=? AND
            state='Approved' AND kind IN ('Return','Exchange','Warranty','Damaged item')""",
                (oid,),
            ).fetchone(),
            "Approve the return first.",
            409,
        )
    else:
        check(
            kind == "outbound"
            and o["state"] in ("processing", "prepared", "packing")
            and not db.execute("SELECT 1 FROM owed WHERE oid=?", (oid,)).fetchone(),
            "Order is not ready.",
            409,
        )
    return o


def change(db, user, demo, data):
    oid = field(data, "id")
    action = field(data, "action")
    if action == "reconcile_label":
        check(
            user["role"] == "admin",
            "An administrator must review provider records.",
            403,
        )
        rate = field(data, "rate", 80)
        outcome = field(data, "outcome")
        check(outcome in ("Not purchased", "Purchased externally"))
        reference = field(data, "reference", 120)
        check(
            db.execute(
                """UPDATE shipping_attempts SET status=? WHERE rate=? AND oid=? AND status='Pending'""",
                (outcome, rate, oid),
            ).rowcount,
            "This attempt has already been reviewed.",
            409,
        )
        db.execute(
            "INSERT INTO admin_audit(actor,action,target) VALUES(?,?,?)",
            (
                user["email"],
                "Label review " + outcome,
                oid + " " + rate + " " + reference,
            ),
        )
        db.execute("DELETE FROM shipment_quotes WHERE oid=?", (oid,))
        return oid
    if action == "label":
        # Recheck every variant at purchase, including mixed orders and older quotes.
        rules = db.execute(
            """SELECT r.rules FROM orders o JOIN json_each(o.items) line
               JOIN sale_reviews r ON r.variant=json_extract(line.value, '$.variant')
               WHERE o.id=?""",
            (oid,),
        )
        check(
            not any(eligibility.flagged(json.loads(row[0])) for row in rules),
            "Ship with the approved hazmat carrier and add tracking manually.",
            409,
        )
    provider = mode(demo)
    check(provider != "Disabled", "Shipping provider is disabled.", 409)
    mock = provider == "Simulation"
    if action == "track":
        key = field(data, "label", 100)
        label = db.execute(
            "SELECT * FROM labels WHERE oid=? AND id=?", (oid, key)
        ).fetchone()
        check(label, "Label unavailable.", 404)
        status = status_for(label, mock)
        record_status(db, label, status)
        return key
    if action == "rates":
        kind = field(data, "kind")
        o = eligible(db, oid, kind)
        check(parcels.releasable(db, json.loads(o["items"]), demo, oid),
              "Shipping held for product review.", 409)
        info = market.profile(db) if market.currency(db) == "USD" else {}
        dest = db.execute(
            "SELECT * FROM shipping_addresses WHERE oid=?", (oid,)
        ).fetchone()
        check(
            dest and info.get("company"), "Set up a US sender and use a US order first."
        )
        box = {
            k: str(number(data, k, 1, 10000))
            for k in ("length", "width", "height", "weight")
        }
        box.update(distance_unit="in", mass_unit="oz")
        origin = {
            "name": info["company"],
            "street1": info["street"],
            "city": info["suburb"],
            "state": info["state"],
            "zip": info["postcode"],
            "country": "US",
            "email": info["email"],
        }
        recipient = {
            "name": o["name"],
            "street1": dest["street"],
            "city": dest["city"],
            "state": dest["state"],
            "zip": o["postcode"],
            "country": "US",
        }
        if mock:
            rates: list[dict] = [
                {
                    "object_id": secrets.token_hex(16),
                    "provider": "USPS",
                    "currency": "USD",
                    "amount": "6.50",
                    "servicelevel": {"name": "Demo Ground"},
                }
            ]
        else:
            result = request(
                "/shipments/",
                {
                    "address_from": origin,
                    "address_to": recipient,
                    "parcels": [box],
                    "extra": {"is_return": True} if kind == "return" else {},
                    "async": False,
                },
            )
            rates = result.get("rates", [])
        db.execute("DELETE FROM shipment_quotes WHERE oid=?", (oid,))
        saved = 0
        for rate in rates[:50]:
            if rate.get("currency") != "USD" or not re.fullmatch(
                "[a-zA-Z0-9_-]{1,80}", rate.get("object_id", "")
            ):
                continue
            carrier = field(rate, "provider")
            if kind == "return" and carrier.lower() not in ("usps", "fedex", "ups"):
                continue
            try:
                amount = int(Decimal(str(rate.get("amount"))) * 100)
            except (InvalidOperation, ValueError, OverflowError):
                continue
            if not 0 <= amount <= 10000000:
                continue
            desc = carrier + " · " + field(rate["servicelevel"], "name")
            db.execute(
                "INSERT OR REPLACE INTO shipment_quotes VALUES(?,?,?,?,?,?,?)",
                (
                    rate["object_id"],
                    oid,
                    kind,
                    desc,
                    amount,
                    "USD",
                    int(time.time()) + 600,
                ),
            )
            saved += 1
        check(saved, "No eligible US carrier rate was returned.", 409)
        return oid
    check(action == "label")
    rid = field(data, "rate", 80)
    rate = db.execute(
        "SELECT * FROM shipment_quotes WHERE id=? AND oid=? AND expires>unixepoch()",
        (rid, oid),
    ).fetchone()
    check(rate, "Request fresh carrier rates.", 409)
    kind = rate["kind"]
    o = eligible(db, oid, kind)
    check(
        parcels.releasable(db, json.loads(o["items"]), demo, oid),
        "Dispatch held for SKU review.",
        409,
    )
    check(
        not db.execute(
            "SELECT 1 FROM shipping_attempts WHERE oid=? AND kind=? AND status='Pending'",
            (oid, kind),
        ).fetchone(),
        "Previous label purchase unconfirmed. Resolve with the carrier before retrying.",
        409,
    )
    db.execute(
        "INSERT INTO shipping_attempts VALUES(?,?,?,'Pending')", (rid, oid, kind)
    )
    db.execute("DELETE FROM shipment_quotes WHERE oid=?", (oid,))
    db.execute(
        "INSERT INTO admin_audit(actor,action,target) VALUES(?,'Requested carrier label',?)",
        (user["email"], rid),
    )
    db.commit()
    if mock:
        response = {
            "status": "SUCCESS",
            "object_id": secrets.token_hex(16),
            "tracking_number": "DEMO" + secrets.token_hex(5),
            "label_url": "",
        }
    else:
        response = request(
            "/transactions/", {"rate": rid, "label_file_type": "PDF", "async": False}
        )
    check(
        response.get("status") == "SUCCESS",
        "Label creation unconfirmed. Review the provider dashboard.",
        409,
    )
    link = response.get("label_url", "")
    check(
        mock or (urlsplit(link).scheme == "https" and urlsplit(link).hostname),
        "Unconfirmed label link.",
        409,
    )
    identifier = field(response, "object_id")
    check(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", identifier))
    tracking = field(response, "tracking_number")
    db.execute("BEGIN IMMEDIATE")
    db.execute(
        "INSERT INTO labels(id,oid,kind,url,tracking,carrier) VALUES(?,?,?,?,?,?)",
        (identifier, oid, kind, link, tracking, rate["rate"].split(" · ")[0]),
    )
    db.execute("UPDATE shipping_attempts SET status='Created' WHERE rate=?", (rid,))
    if provider == "Live":
        db.execute(
            "INSERT INTO expenses(category,amount,note) VALUES('Carrier label',?,?)",
            (rate["price"], identifier),
        )
    return identifier


def status_for(label, mock=False):
    if mock:
        return "TRANSIT"
    data = request("/transactions/" + label["id"] + "/")
    check(
        data.get("tracking_number") == label["tracking"],
        "Carrier response mismatch.",
        409,
    )
    status = data.get("tracking_status")
    check(
        status
        in ("PRE_TRANSIT", "TRANSIT", "DELIVERED", "RETURNED", "FAILURE", "UNKNOWN"),
        "Tracking is not available yet.",
        409,
    )
    return status


def record_status(db, label, status):
    key = "track:" + label["id"]
    old = db.execute("SELECT detail FROM automation WHERE id=?", (key,)).fetchone()
    db.execute(
        "INSERT OR REPLACE INTO automation VALUES(?,unixepoch(),?)", (key, status)
    )
    if not old or old[0] != status:
        db.execute(
            "INSERT INTO records(order_id,event,detail) VALUES(?,?,?)",
            (
                label["oid"],
                label["kind"].title() + " carrier update · " + status,
                label["tracking"],
            ),
        )
