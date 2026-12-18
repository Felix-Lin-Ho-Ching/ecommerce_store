"""A single settlement currency per database. US rates are merchant decisions."""

import json
import os
import re
from decimal import Decimal

import zipcodes

from .common import check, field, number, rows, valid

STATES = [
    "AK",
    "AL",
    "AR",
    "AZ",
    "CA",
    "CO",
    "CT",
    "DC",
    "DE",
    "FL",
    "GA",
    "HI",
    "IA",
    "ID",
    "IL",
    "IN",
    "KS",
    "KY",
    "LA",
    "MA",
    "MD",
    "ME",
    "MI",
    "MN",
    "MO",
    "MS",
    "MT",
    "NC",
    "ND",
    "NE",
    "NH",
    "NJ",
    "NM",
    "NV",
    "NY",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VA",
    "VT",
    "WA",
    "WI",
    "WV",
    "WY",
]
ZONES = [
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Phoenix",
    "America/Los_Angeles",
    "America/Anchorage",
    "America/Adak",
    "Pacific/Honolulu",
]
SCHEMA = """
CREATE TABLE business(id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE TABLE shipping_zones(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,method TEXT,states TEXT,low TEXT,high TEXT,fee INTEGER,threshold INTEGER);
CREATE TABLE sales_rates(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,state TEXT,low TEXT,high TEXT,ppm INTEGER,delivery INTEGER);
CREATE TABLE order_market(order_id TEXT PRIMARY KEY,currency TEXT,seller TEXT,zone TEXT,state TEXT,revision INTEGER)
"""


def bind(db):
    """Called under the instance-mode write lock, before any catalog migration."""
    requested = os.getenv("STORE_MARKET")
    existing = db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='store_market'"
    ).fetchone()
    if existing:
        saved = db.execute("SELECT country FROM store_market WHERE id=1").fetchone()[0]
    else:
        legacy = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN ('orders','products','variants')"
        ).fetchone()
        saved = "AU" if legacy else requested or "US"
        db.execute(
            "CREATE TABLE store_market(id INTEGER PRIMARY KEY CHECK(id=1),country TEXT CHECK(country IN ('US','AU')) NOT NULL)"
        )
    if saved not in ("US", "AU") or requested is not None and requested != saved:
        raise SystemExit(
            "STORE_MARKET must match this database. Use a separate database for US and AU."
        )
    if not existing:
        db.execute("INSERT INTO store_market VALUES(1,?)", (saved,))
    return saved


def currency(db):
    return (
        "USD"
        if db.execute("SELECT country FROM store_market").fetchone()[0] == "US"
        else "AUD"
    )


def initialize(db, demo):
    if currency(db) != "USD" or db.execute("SELECT 1 FROM business").fetchone():
        return
    profile = {"timezone": ZONES[0]}
    if demo:
        profile.update(
            company="Demo Store LLC",
            street="1 Example Way",
            suburb="Boston",
            state="MA",
            postcode="02108",
            email="support@store.test",
        )
        for name, method, states, fee, threshold in [
            (
                "Contiguous US",
                "parcel",
                [s for s in STATES if s not in ("AK", "HI")],
                995,
                10000,
            ),
            ("Alaska and Hawaii", "parcel", ["AK", "HI"], 1995, None),
            ("Amazon Standard", "mcf", STATES, 0, None),
        ]:
            db.execute(
                "INSERT INTO shipping_zones VALUES(NULL,?,?,?,'','',?,?)",
                (name, method, ",".join(states), fee, threshold),
            )
    db.execute("INSERT INTO business VALUES(1,?,1)", (json.dumps(profile),))


def profile(db):
    return json.loads(db.execute("SELECT profile FROM business").fetchone()[0])


def zones(db):
    return rows(
        db,
        """SELECT z.*,coalesce(s.ground,0) ground,coalesce(s.adult,0) adult
                       FROM shipping_zones z LEFT JOIN service_options s ON z.id=s.zone_id ORDER BY z.id""",
    )


def public(db):
    if currency(db) == "AUD":
        return {"country": "AU", "currency": "AUD", "timezone": "Australia/Sydney"}
    return {
        "country": "US",
        "currency": "USD",
        "timezone": profile(db)["timezone"],
        "states": STATES,
        "zones": zones(db),
    }


def dashboard(db, user, demo, query):
    settings = public(db)
    if settings["country"] == "AU":
        return settings
    from . import eligibility

    return settings | {
        "profile": profile(db),
        "timezones": ZONES,
        "demo": demo,
        "reviews": list(eligibility.reviews(db).values()),
    }


def zip_code(post, state=None):
    check(
        isinstance(post, str) and re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", post),
        "Enter a ZIP code or ZIP+4.",
    )
    matches = zipcodes.matching(post[:5])
    check(
        any(
            m["active"]
            and m["state"] in STATES
            and (state is None or m["state"] == state)
            for m in matches
        ),
        "Check your US state and ZIP code.",
    )
    return post


def location(data):
    state = field(data, "state", 2).upper()
    check(
        data.get("country", "US") == "US" and state in STATES,
        "Choose a US state or DC.",
    )
    post = zip_code(field(data, "postcode", 10), state)
    street, city = field(data, "street", 80), field(data, "suburb", 50)
    check(
        street.isprintable()
        and any(c.isalpha() for c in street)
        and any(c.isdigit() for c in street)
        and re.fullmatch(r"[^\W\d_][\w .'-]*", city),
        "Check street address and city.",
    )
    return {"street": street, "suburb": city, "state": state, "postcode": post}


def bounds(data):
    low, high = (field(data, k, 5, optional=True) for k in ("low", "high"))
    check(
        (not low and not high)
        or (
            re.fullmatch("[0-9]{5}", low)
            and re.fullmatch("[0-9]{5}", high)
            and low <= high
        ),
        "Enter both five-digit ZIP limits in order or leave both blank.",
    )
    return low, high


def decimal_units(data, key, precision, maximum):
    raw = field(data, key, 16)
    check(
        re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1," + str(precision) + "})?", raw),
        f"Check {key}.",
    )
    value = int(Decimal(raw) * 10**precision)
    check(value <= maximum, f"Check {key}.")
    return value


def bump(db):
    db.execute("UPDATE business SET revision=revision+1")


def change(db, user, demo, data):
    check(currency(db) == "USD", "This database is bound to AUD.", 409)
    action = field(data, "action")
    if action == "review":
        from . import eligibility

        key = eligibility.save(db, user, data)
    elif action == "business":
        info = location(data)
        info.update(
            company=field(data, "company", 100),
            email=field(data, "email", 254),
            timezone=field(data, "timezone"),
            phone=field(data, "phone", 30, optional=True),
            showContact=data.get("showContact") == "on",
        )
        check(
            info["company"].isprintable()
            and valid(info["email"])
            and info["timezone"] in ZONES,
            "Check business name, email and time zone.",
        )
        check(
            not info["showContact"]
            or re.fullmatch(r"[+0-9 ().-]{7,30}", info["phone"]),
            "Add a public phone number before publishing contact details.",
        )
        db.execute("UPDATE business SET profile=?", (json.dumps(info),))
        key = 1
    elif action == "remove":
        key = number(data, "id")
        db.execute("DELETE FROM service_options WHERE zone_id=?", (key,))
        check(db.execute("DELETE FROM shipping_zones WHERE id=?", (key,)).rowcount)
    else:
        check(action == "zone")
        name = field(data, "name", 60)
        method = field(data, "method")
        check(method in ("parcel", "local", "mcf"))
        codes = field(data, "states", 256).upper()
        states = set(STATES) if codes == "ALL" else set(re.split(r"[,\s]+", codes))
        check(states and states <= set(STATES), "Use two-letter state codes or ALL.")
        low, high = bounds(data)
        fee = decimal_units(data, "fee", 2, 9999999) if method != "mcf" else 0
        threshold = (
            decimal_units(data, "threshold", 2, 99999999)
            if method != "mcf" and data.get("threshold")
            else None
        )
        key = number(data, "id") if data.get("id") else 0
        for old in zones(db):
            if (
                old["id"] != key
                and old["method"] == method
                and states.intersection(old["states"].split(","))
            ):
                check(
                    not (old["low"] <= high and old["high"] >= low),
                    "Another zone covers this method, state and ZIP range.",
                    409,
                )
        values = (name, method, ",".join(sorted(states)), low, high, fee, threshold)
        if key:
            check(
                db.execute(
                    "UPDATE shipping_zones SET name=?,method=?,states=?,low=?,high=?,fee=?,threshold=? WHERE id=?",
                    (*values, key),
                ).rowcount
            )
        else:
            key = db.execute(
                "INSERT INTO shipping_zones VALUES(NULL,?,?,?,?,?,?,?)", values
            ).lastrowid
        ground, adult = (data.get(k) == "on" for k in ("ground", "adult"))
        check(
            method == "parcel" or not (ground or adult),
            "Service options require a parcel zone.",
        )
        db.execute(
            "INSERT OR REPLACE INTO service_options VALUES(?,?,?)", (key, ground, adult)
        )
    if action != "review":
        db.execute("DELETE FROM settings WHERE key IN ('taxReview','providers')")
    bump(db)
    return key


def shipping(db, addr, method, subtotal, lines=()):
    applicable = [
        z
        for z in zones(db)
        if z["method"] == method
        and addr["state"] in z["states"].split(",")
        and (not z["low"] or z["low"] <= addr["postcode"][:5] <= z["high"])
    ]
    check(applicable, "No delivery service for this address and method.", 409)
    zone = max(applicable, key=lambda z: bool(z["low"]))
    check(
        not any(line.get("groundOnly") for line in lines) or zone["ground"],
        "A ground service is required and unavailable for this destination.",
        403,
    )
    check(
        not any(line.get("adultSignature") for line in lines) or zone["adult"],
        "Adult signature delivery is unavailable for this destination.",
        403,
    )
    free = zone["threshold"] is not None and subtotal >= zone["threshold"]
    return zone["name"], 0 if free else zone["fee"]


def rate_change(db, data):
    action = field(data, "action")
    if action == "remove":
        key = number(data, "id")
        check(db.execute("DELETE FROM sales_rates WHERE id=?", (key,)).rowcount)
    else:
        check(action == "add")
        state = field(data, "state", 2).upper()
        check(state in STATES)
        low, high = bounds(data)
        ppm = decimal_units(data, "rate", 4, 1000000)
        key = number(data, "id") if data.get("id") else 0
        check(
            not db.execute(
                "SELECT 1 FROM sales_rates WHERE state=? AND id!=? AND low<=? AND high>=?",
                (state, key, high, low),
            ).fetchone(),
            "A rule already covers this state and ZIP range.",
            409,
        )
        values = (
            field(data, "name", 50),
            state,
            low,
            high,
            ppm,
            number(data, "delivery", 0, 1),
        )
        if key:
            check(
                db.execute(
                    "UPDATE sales_rates SET name=?,state=?,low=?,high=?,ppm=?,delivery=? WHERE id=?",
                    (*values, key),
                ).rowcount
            )
        else:
            key = db.execute(
                "INSERT INTO sales_rates VALUES(NULL,?,?,?,?,?,?)", values
            ).lastrowid
    db.execute("DELETE FROM settings WHERE key='taxReview'")
    bump(db)
    return key


def uncovered_states(db):
    """Conservatively require a tax decision across each advertised zone."""
    rates = rows(db, "SELECT state,low,high FROM sales_rates ORDER BY low")
    missing = set()
    for zone in zones(db):
        for state in zone["states"].split(","):
            start, end = int(zone["low"] or 0), int(zone["high"] or 99999)
            for rate in rates:
                if rate["state"] == state and int(rate["low"] or 0) <= start:
                    start = max(start, int(rate["high"] or 99999) + 1)
            if start <= end:
                missing.add(state)
    return sorted(missing)


def tax(db, addr, net, delivery, demo):
    rate = db.execute(
        """SELECT * FROM sales_rates WHERE state=? AND (low='' OR ? BETWEEN low AND high)
                       ORDER BY low DESC LIMIT 1""",
        (addr["state"], addr["postcode"][:5]),
    ).fetchone()
    check(rate or demo, "Sales tax is not configured for this destination.", 409)
    ppm = rate["ppm"] if rate else 0

    def part(amount):
        return (amount * ppm + 500000) // 1000000

    return {
        "name": addr["state"] + " · " + (rate["name"] if rate else "Demo only"),
        "mode": "exclusive",
        "bps": ppm / 100,
        "goods": part(net),
        "shipping": part(delivery) if rate and rate["delivery"] else 0,
    }


def snapshot(db, oid, quote, state):
    info = profile(db)
    issuer = "{company} • {street}, {suburb}, {state} {postcode}, US • {email}".format(
        **info
    )
    db.execute(
        "INSERT INTO order_market VALUES(?,?,?,?,?,?)",
        (oid, "USD", issuer, quote["zone"], state, quote["revision"]),
    )
