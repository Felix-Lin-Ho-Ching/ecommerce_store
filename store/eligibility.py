"""US sale reviews and delivery eligibility for each variant."""

import hashlib
import json
import os
import re
import unicodedata
from functools import lru_cache

import zipcodes

from . import market
from .common import check, field, number

SCHEMA = """
CREATE TABLE sale_reviews(
 variant TEXT PRIMARY KEY, identity TEXT NOT NULL, revision INTEGER NOT NULL,
 rules TEXT NOT NULL, actor TEXT NOT NULL, reviewed TEXT DEFAULT CURRENT_TIMESTAMP)
"""


def city_key(value):
    return "".join(
        c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isalnum()
    )


@lru_cache(maxsize=51)
def postal_names(state):
    return frozenset(
        city_key(name)
        for record in zipcodes.filter_by_state(state)
        if record["active"]
        for name in [
            record["city"],
            *record["acceptable_cities"],
            *record["unacceptable_cities"],
        ]
    )


def reviews(db):
    result = {}
    for row in db.execute("""
        SELECT v.id,v.sku,v.label,p.name,p.description,p.feature,r.identity,r.revision,r.rules
        FROM variants v JOIN products p ON p.id=v.product_id
        LEFT JOIN sale_reviews r ON r.variant=v.id
        WHERE v.active=1 AND p.active=1 ORDER BY p.name,v.label
    """):
        identity = hashlib.sha256(json.dumps(tuple(row[:6])).encode()).hexdigest()
        rule = json.loads(row["rules"]) if row["rules"] else {}
        if row["identity"] != identity:
            rule["route"] = "hold" if row["rules"] else "unreviewed"
        result[row["id"]] = dict(
            rule,
            identity=identity,
            id=row["id"],
            sku=row["sku"],
            name=row["name"],
            label=row["label"],
            revision=row["revision"] or 0,
        )
    return result


def save(db, user, data):
    variant = field(data, "variant")
    current = reviews(db).get(variant)
    check(
        current
        and current["revision"] == number(data, "revision", 0)
        and current["identity"] == field(data, "identity"),
        "Listing or review changed. Reload and review again.",
        409,
    )
    route = field(data, "route")
    check(route in ("hold", "special", "store", "amazon", "either"))
    age = number(data, "age", 0, 99)
    check(
        age == 0 or age >= 18, "Use zero for no confirmation or an age of at least 18."
    )
    states = sorted(
        set(
            field(data, "denyStates", 256, optional=True)
            .upper()
            .replace(",", " ")
            .split()
        )
    )
    check(set(states) <= set(market.STATES), "Check blocked state codes.")
    postcodes = sorted(
        set(field(data, "denyZips", 6000, optional=True).replace(",", " ").split())
    )
    check(
        all(re.fullmatch("[0-9]{5}", z) for z in postcodes),
        "Enter five-digit ZIP codes.",
    )
    cities = []
    for entry in field(data, "denyCities", 4000, optional=True).splitlines():
        if not entry.strip():
            continue
        state, _, city = entry.strip().partition(" ")
        check(
            state.upper() in market.STATES
            and re.fullmatch(r"[^\W\d_][\w .'-]{0,49}", city.strip()),
            "Use a state code and city on each line, for example MA Boston.",
        )
        check(
            city_key(city.strip()) in postal_names(state.upper()),
            "Unknown city for this state. Check the name or block a wider area.",
        )
        cities.append([state.upper(), city.strip()])
    ages = {}
    for entry in field(data, "stateAges", 800, optional=True).splitlines():
        if not entry.strip():
            continue
        code, _, minimum = entry.strip().upper().partition(" ")
        check(
            code in market.STATES
            and code not in ages
            and minimum.strip() in ("18", "21"),
            "Use one state and age per line, such as MA 21.",
        )
        ages[code] = int(minimum)
    rule = {
        "stateAges": ages,
        "restricted": data.get("restricted") == "on",
        "hazmat": data.get("hazmat") == "on",
        "adult": data.get("adult") == "on",
        "prop65": data.get("prop65") == "on",
        "route": route,
        "age": age,
        "states": states,
        "cities": cities,
        "zips": postcodes,
        "warning": field(data, "warning", 1500, optional=True),
    }
    check(
        not rule["prop65"] or rule["warning"], "Supply the approved California warning."
    )
    db.execute(
        """INSERT OR REPLACE INTO sale_reviews(variant,identity,revision,rules,actor)
                  VALUES(?,?,?,?,?)""",
        (
            variant,
            current["identity"],
            current["revision"] + 1,
            json.dumps(rule),
            user["email"],
        ),
    )
    return variant


def special_sales_enabled():
    return os.getenv("SPECIAL_SALES_AUTHORIZED") == "1"


def flagged(rule):
    return any(rule.get(key) for key in ("restricted", "hazmat", "adult"))


def permitted(rule, demo, method=None):
    if not rule:
        return False
    route = rule["route"]
    if flagged(rule):
        if method not in (None, "parcel"):
            return False
        if route == "unreviewed":
            return demo
        return route in ("special", "store", "either") and (
            demo or special_sales_enabled()
        )
    if route == "unreviewed":
        return demo
    if route == "either":
        return True
    if route == "store":
        return method in (None, "parcel", "local")
    return route == "amazon" and method in (None, "mcf")


def destination_allowed(rule, address):
    state, post = address["state"], address["postcode"][:5]
    if state in rule.get("states", []) or post in rule.get("zips", []):
        return False
    denied = {city_key(city) for code, city in rule.get("cities", []) if code == state}
    if not denied:
        return True
    # Reject the whole ZIP if any known mailing name is blocked. Free text
    # cannot override a denial. Postal names are not municipal boundaries.
    entered = city_key(address["suburb"])
    names: set[str] = set()
    acceptable: set[str] = set()
    for record in zipcodes.matching(post):
        if record["state"] == state and record["active"]:
            acceptable.update(
                city_key(n) for n in [record["city"], *record["acceptable_cities"]]
            )
            names.update(city_key(n) for n in record["unacceptable_cities"])
    return entered in acceptable and not denied.intersection(names | acceptable)


def minimum_age(rule, state):
    return max(
        rule.get("age", 0),
        rule.get("stateAges", {}).get(state, 0),
        21 if rule.get("adult") else 0,
    )


def terms(db, demo):
    import cms

    pages = cms.pages(cms.applied(db, demo))
    current = {
        p["type"]: p
        for p in pages.values()
        if p["type"] in ("terms", "privacy", "shipping", "returns")
    }
    revision = hashlib.sha256(json.dumps(current, sort_keys=True).encode()).hexdigest()
    return {
        "version": revision,
        "links": {key: "/pages/" + p["slug"] for key, p in current.items()},
    }


def check_cart(db, lines, destination, data, demo):
    rules = reviews(db)
    age = 0
    for line in lines:
        rule = rules[line["variant"]]
        check(
            permitted(rule, demo, data["method"]),
            "This item is unavailable for this delivery method.",
            403,
        )
        check(
            destination_allowed(rule, destination),
            "An item cannot be sold to this destination.",
            403,
        )
        age = max(age, minimum_age(rule, destination["state"]))
        if rule.get("hazmat"):
            line["groundOnly"] = True
        if rule.get("adult"):
            line["adultSignature"] = True
        if rule["revision"]:
            line["saleReview"] = rule["revision"]
    if age:
        check(
            data.get("ageConfirmation") == str(age),
            f"Confirm you are at least {age} years old.",
            403,
        )
        for line in lines:
            line["ageConfirmed"] = age
    check(
        data.get("termsAccepted") == "on",
        "Accept the terms and local-law acknowledgement.",
        403,
    )
    current = terms(db, demo)
    check(
        data.get("termsVersion") == current["version"]
        or (not current["links"] and not data.get("termsVersion")),
        "Policies changed. Refresh checkout and review the terms again.",
        409,
    )
    return current["version"]


def release(db, lines, demo, oid, replacement=False):
    if market.currency(db) != "USD":
        return True
    order = db.execute(
        """SELECT method,postcode,city AS suburb,shipping_addresses.state FROM orders
        JOIN shipping_addresses ON oid=orders.id WHERE orders.id=?""",
        (oid,),
    ).fetchone()
    if not order:
        return False
    rules = reviews(db)
    for line in lines:
        rule = rules.get(line["variant"])
        if not permitted(rule, demo, order["method"]) or not destination_allowed(
            rule, order
        ):
            return False
        if replacement:
            if (
                minimum_age(rule, order["state"])
                or rule.get("warning")
                or rule.get("hazmat")
            ):
                return False
        elif rule["revision"] != line.get("saleReview", 0) or minimum_age(
            rule, order["state"]
        ) > line.get("ageConfirmed", 0):
            return False
    return True
