"""Validate local wire examples against checksum-pinned Amazon Swagger models, without SP-API access."""

import hashlib
import json
import sqlite3
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from jsonschema import Draft4Validator, FormatChecker

from checks.mcf_checks import CART, V1, sandbox
from mcf.config import Permit
from mcf.contracts import address, order_body
from mcf.mock import Mock
from mcf.spapi import TOKEN_URL, Amazon

BASE = "https://raw.githubusercontent.com/amzn/selling-partner-api-models/d2f82d9afd02b18f3ba8ac9c4773b06a3475eb01/models/"


def model(path, sha):
    if len(sys.argv) > 1:
        raw = (Path(sys.argv[1]) / Path(path).name).read_bytes()
    else:
        with urllib.request.urlopen(BASE + path, timeout=20) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Review changed Amazon model before use.")
    return json.loads(raw)


def main():
    outbound = model(
        "fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json",
        "ee71d7b61e76641e35f7eb4b1077dd78c138285ec41805cf6f05974227d4a9a9",
    )
    fba = model(
        "fba-inventory-api-model/fbaInventory.json",
        "7c14bcdb22de8ca2df45e5a40f2a422cff344d45985a68b9515b2e800edcc5ab",
    )
    sellers = model(
        "sellers-api-model/sellers.json",
        "497862ea32de8040453649986e2cd7c6fcc15b55e8022becc783e4a6d6ffcffd",
    )
    for country in ("US","AU"):
        validate_market(outbound,fba,sellers,country)


def validate_market(outbound,fba,sellers,country):
    cfg = sandbox(country)
    cart = CART if country=="AU" else CART | {"state":"MA","suburb":"Boston","postcode":"02108-1234"}
    permit = Permit(V1, "Puzzles", "a" * 64, "SELLER-1", "B000000001", "Sky puzzle")
    lines = [{"sellerSku": permit.sellerSku, "qty": 2}]
    responses: list[tuple[int, dict]] = []

    def validate(doc, ref, data):
        schema = {"definitions": doc["definitions"], **ref}
        Draft4Validator(schema, format_checker=FormatChecker()).validate(data)

    def send(request, timeout):
        if request.full_url == TOKEN_URL:
            return 200, {"access_token": "local-only", "expires_in": 3600}
        url = urlsplit(request.full_url)
        path = url.path.replace("FF-123", "{orderId}")
        doc = {"/fba": fba, "/sellers": sellers}.get("/" + path.split("/")[1], outbound)
        operation = doc["paths"][path][request.get_method().lower()]
        body = json.loads(request.data) if request.data else None
        params = parse_qs(url.query)
        query_names = {p["name"] for p in operation["parameters"] if p["in"] == "query"}
        assert set(params) <= query_names
        for p in operation.get("parameters", []):
            if p["in"] == "body":
                validate(doc, p["schema"], body)
            if p["in"] == "query" and p.get("required"):
                assert p["name"] in params
        code, response = responses.pop(0)
        validate(doc, operation["responses"][str(code)]["schema"], response)
        print(operation["operationId"], code, "validated")
        return code, response

    with TemporaryDirectory() as tmp:

        def connect():
            db = sqlite3.connect(Path(tmp) / "fixture.db")
            db.row_factory = sqlite3.Row
            return db

        db = connect()
        db.executescript(Path("mcf/schema.sql").read_text())
        db.close()
        mock = Mock(connect)
        api = Amazon(cfg, send)
        responses.append((200, {"payload": [{
            "marketplace": {
                "id": cfg.market, "countryCode": country, "name": "Australia" if country=="AU" else "United States",
                "defaultCurrencyCode": cfg.currency, "defaultLanguageCode": "en_"+country, "domainName": "amazon.com.au" if country=="AU" else "amazon.com",
            },
            "participation": {"isParticipating": True, "hasSuspendedListings": False},
            "storeName": "Synthetic Toys",
        }]}))
        api.verify_marketplace(api.token())
        responses.append(
            (
                200,
                {
                    "payload": {
                        "granularity": {"granularityType": "Marketplace", "granularityId": cfg.market},
                        "inventorySummaries": mock.inventory([permit]),
                    }
                },
            )
        )
        api.inventory([permit])
        preview = order_body(lines, address(cart,country))
        responses.append((200, mock.preview(preview)))
        api.preview(preview)
        order = order_body(lines, address(cart,country), "FF-123")
        responses.append((202, mock.create(order)))
        api.create(order)
        responses.append((200, mock.get("FF-123")))
        api.create(order)
        responses.append((200, mock.get("FF-123")))
        api.get("FF-123")
        responses.append((202, {}))
        api.cancel("FF-123")
        assert not responses


if __name__ == "__main__":
    main()
