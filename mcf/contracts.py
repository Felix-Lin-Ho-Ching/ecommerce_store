"""Outbound 2026-07-04 payloads, shipping estimates and minimal customer tracking."""

import re
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from .spapi import Problem

STATES = {"NSW", "VIC", "ACT", "TAS", "NT", "QLD", "SA", "WA"}
LEVEL = {"serviceTiers": ["STANDARD"]}


def address(data, country="AU"):
    if country=="US":
        from store import market
        from store.common import Invalid
        try:
            data = data | market.location(data)
        except Invalid:
            raise Problem("address") from None
    elif country!="AU":
        raise Problem("address")
    values = [data.get(k) for k in ("name", "street", "suburb", "state", "postcode")]
    if not all(isinstance(v, str) and v.strip() and v.isprintable() for v in values):
        raise Problem("address")
    name, street, city, state, post = (v.strip() for v in values)
    if (
        len(name) > 50
        or not any(c.isalpha() for c in name)
        or not 3 <= len(street) <= 80
        or not any(c.isalpha() for c in street)
        or not any(c.isdigit() for c in street)
        or len(city) > 50
        or not re.fullmatch(r"[^\W\d_][\w .'-]*", city)
        or (country=="AU" and (state not in STATES or not re.fullmatch("[0-9]{4}",post) or int(post)<800))
        or data.get("country",country)!=country
    ):
        raise Problem("address")
    return {
        "name": name,
        "addressLine1": street,
        "city": city,
        "stateOrRegion": state,
        "postalCode": post,
        "countryCode": country,
    }


def order_body(lines, destination, ref=None):
    items = []
    for index, line in enumerate(lines, 1):
        item = {
            "product": {"productIdentifier": {"amazonSku": line["sellerSku"]}},
            "amount": {"unit": "EACHES", "value": str(line["qty"])},
        }
        if ref:
            item["lineItemId"] = str(index)
        items.append(item)
    result: dict = {
        "destination": {"deliveryAddress": destination},
        "origin": {"countryCode": destination["countryCode"]},
        "fulfillmentConfiguration": {"serviceLevel": LEVEL},
        "lineItems": items,
    }
    if ref:
        result["orderId"] = ref
        result["fulfillmentConfiguration"].update(action="SHIP", policy="FILL_OR_KILL")
    else:
        result["excludeEstimatedFees"] = False
    return result


def quantity(amount):
    value = amount["value"]
    if (
        amount.get("unit", "EACHES") != "EACHES"
        or not isinstance(value, str)
        or not re.fullmatch(r"[1-9]\d{0,4}(\.0+)?", value)
    ):
        raise Problem("invalid_response")
    return int(value.split(".")[0])


def stamp(value):
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo:
        raise Problem("invalid_response")
    return dt.astimezone(UTC)


def shipping(preview, lines, currency="AUD"):
    if preview.get("constraints") or not preview["plannedShipments"]:
        raise Problem("unavailable")
    total = 0
    quantities: Counter[str] = Counter()
    starts, ends = [], []
    for shipment in preview["plannedShipments"]:
        for part in shipment["items"]:
            quantities[part["productIdentifier"]["amazonSku"]] += quantity(part["amount"])
        choices = [
            (offer, offer["fulfillmentConfiguration"]["serviceLevel"]) for offer in shipment.get("offers", [])
        ]
        choices = [(o, s) for o, s in choices if s.get("serviceTier") == "STANDARD"]
        if len(choices) != 1:
            raise Problem("unavailable")
        offer, level = choices[0]
        price = offer["estimatedPrice"]["totalPrice"]
        if price["currencyCode"] != currency or not re.fullmatch(r"\d{1,6}(\.\d{1,8})?", price["amount"]):
            raise Problem("unavailable")
        cents = Decimal(price["amount"]) * 100
        if int(cents) != cents:
            raise Problem("unavailable")
        total += int(cents)
        window = level["deliveryInterval"]
        start, end = stamp(window["startTime"]), stamp(window["endTime"])
        if end < start or end <= datetime.now(UTC):
            raise Problem("unavailable")
        starts.append(start)
        ends.append(end)
    if quantities != Counter({line["sellerSku"]: line["qty"] for line in lines}):
        raise Problem("unavailable")
    return {"fee": total, "earliest": min(starts).date().isoformat(), "latest": max(ends).date().isoformat()}


def safe_code(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w .:/-]{1,120}", value, re.ASCII):
        raise Problem("invalid_response")
    return value


def shipment_state(response, ref, expected):
    order = response["order"]
    if order["orderId"] != ref or not order["receiveTime"]:
        raise Problem("identity")
    actual = {
        i["lineItemId"]: (i["product"]["productIdentifier"]["amazonSku"], quantity(i["amount"]))
        for i in order["lineItems"]
    }
    if len(actual) != len(order["lineItems"]) or actual != {
        str(n): (line["sellerSku"], line["qty"]) for n, line in enumerate(expected, 1)
    }:
        raise Problem("identity")
    status = order["status"]
    if status not in ("PROCESSING", "COMPLETE", "COMPLETE_PARTIAL", "CANCELLED", "UNFULFILLABLE", "INVALID"):
        raise Problem("invalid_response")
    shipments = []
    shipped: Counter[str] = Counter()
    for shipment in order.get("shipments", []):
        if shipment["status"] not in ("PROCESSING", "SHIPPED", "CANCELLED"):
            raise Problem("invalid_response")
        items = []
        for item in shipment["items"]:
            line = item["lineItemId"]
            if line not in actual or item["productIdentifier"]["amazonSku"] != actual[line][0]:
                raise Problem("identity")
            qty = quantity(item["amount"])
            if shipment["status"] == "SHIPPED":
                shipped[line] += qty
                if shipped[line] > actual[line][1]:
                    raise Problem("identity")
            items.append(
                {
                    "line": int(line),
                    "qty": qty,
                    "package": safe_code(item["packageId"]) if item.get("packageId") else None,
                }
            )
        packages = []
        for package in shipment.get("packages", []):
            state = package.get("status", "PROCESSING")
            if state not in (
                "PROCESSING",
                "IN_TRANSIT",
                "DELAYED",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
                "UNDELIVERABLE",
                "EXPIRED",
            ):
                raise Problem("invalid_response")
            tracking = package.get("tracking") or {}
            carrier = tracking.get("carrier") or {}
            amazon = tracking.get("amazon") or {}
            number = carrier.get("trackingNumber") or amazon.get("trackingNumber")
            packages.append(
                {
                    "id": safe_code(package["packageId"]),
                    "state": state,
                    "carrier": safe_code(carrier.get("carrierCode") or "Amazon"),
                    "number": safe_code(number) if number else "",
                }
            )
        shipments.append(
            {
                "id": safe_code(shipment["amazonShipmentId"]),
                "state": shipment["status"],
                "items": items,
                "packages": packages,
            }
        )
    sent = sum(shipped.values())
    complete = sent == sum(line["qty"] for line in expected)
    dispatched = [s for s in shipments if s["state"] == "SHIPPED"]
    delivered = bool(dispatched) and all(
        s["packages"] and all(p["state"] == "DELIVERED" for p in s["packages"]) for s in dispatched
    )
    terminal = False
    if status in ("CANCELLED", "UNFULFILLABLE", "INVALID") and not sent:
        state = "cancelled" if status == "CANCELLED" else "unfulfillable"
        terminal = True
    elif status == "COMPLETE_PARTIAL" or (sent and not complete):
        state = "partially shipped"
        terminal = delivered and status != "PROCESSING"
    elif complete and delivered:
        state, terminal = "delivered", True
    elif complete:
        state = "shipped"
    else:
        state = "processing"
    return state, terminal, status, shipments


MALFORMED = (KeyError, TypeError, ValueError, AttributeError, IndexError, InvalidOperation, OverflowError)
