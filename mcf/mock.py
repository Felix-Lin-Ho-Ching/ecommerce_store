"""Credential-free local provider. Never opens a network connection or saves addresses."""

import json
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta

from .spapi import Problem


def moment(days=0):
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


class Mock:
    def __init__(self, connect):
        self.connect = connect

    def inventory(self, permits):
        sold: Counter[str] = Counter()
        with closing(self.connect()) as db:
            for row in db.execute("SELECT items FROM mcf_mock WHERE step>=0"):
                for item in json.loads(row[0]):
                    sold[item["product"]["productIdentifier"]["amazonSku"]] += int(item["amount"]["value"])
        return [
            {
                "sellerSku": p.sellerSku,
                "asin": p.asin,
                "productName": p.title,
                "condition": "NewItem",
                "inventoryDetails": {"fulfillableQuantity": max(0, 25 - sold[p.sellerSku])},
            }
            for p in permits
        ]

    def preview(self, body):
        level = {
            "serviceTier": "STANDARD",
            "deliveryInterval": {"startTime": moment(3), "endTime": moment(5)},
        }
        fee = {"currencyCode": "USD" if body["origin"]["countryCode"]=="US" else "AUD", "amount": "7.50"}
        price = {"rollupPrices": [{"type": "MCFTransportationFee", "value": fee}], "totalPrice": fee}
        offer = {"estimatedPrice": price, "fulfillmentConfiguration": {"serviceLevel": level}}
        items = [
            {"productIdentifier": i["product"]["productIdentifier"], "amount": i["amount"]}
            for i in body["lineItems"]
        ]
        return {"plannedShipments": [{"items": items, "offers": [offer]}]}

    def create(self, body):
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO mcf_mock VALUES (?,?,0,?)",
                (body["orderId"], json.dumps(body["lineItems"]), moment()),
            )
        return {"orderId": body["orderId"], "status": "PROCESSING"}

    def get(self, ref):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE mcf_mock SET step=step+1 WHERE ref=? AND step>=0", (ref,))
            row = db.execute("SELECT * FROM mcf_mock WHERE ref=?", (ref,)).fetchone()
            if not row:
                raise Problem("not_found")
        step = row["step"]
        items = json.loads(row["items"])
        status = "CANCELLED" if step < 0 else "PROCESSING" if step < 3 else "COMPLETE"
        order = {
            "orderId": ref,
            "status": status,
            "receiveTime": row["created"],
            "lineItems": items,
            "shipments": [],
        }
        for index, line in enumerate(items, 1):
            if step < 2 or (step == 2 and index > 1):
                break
            package = f"MOCK-{ref}-{index}"
            part = {
                "lineItemId": line["lineItemId"],
                "productIdentifier": line["product"]["productIdentifier"],
                "amount": line["amount"],
                "packageId": package,
            }
            tracking = {"carrier": {"carrierCode": "DEMO", "trackingNumber": package}}
            box = {
                "packageId": package,
                "tracking": tracking,
                "status": "IN_TRANSIT" if step < 4 else "DELIVERED",
            }
            order["shipments"].append(
                {
                    "amazonShipmentId": f"MOCK-{index}",
                    "status": "SHIPPED",
                    "amazonFacility": {"facilityId": "DEMO"},
                    "items": [part],
                    "packages": [box],
                }
            )
        return {"order": order}

    def cancel(self, ref):
        with closing(self.connect()) as db, db:
            if not db.execute("UPDATE mcf_mock SET step=-1 WHERE ref=? AND step<2", (ref,)).rowcount:
                raise Problem("rejected")
        return {}
