"""Only disposable local data. The real HTTP transport is never used for Amazon, SMTP or payment."""

import hashlib
import hmac
import io
import json
import os
import secrets
import sys
import time
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from checks import security_checks
from mcf.config import Config, Permit, digest
from mcf.service import Service, candidate
from mcf.spapi import OUTBOUND, PARTICIPATIONS, TOKEN_URL, Amazon, Problem, exchange

V1 = "toy-" + "1" * 20
V2 = "toy-" + "2" * 20
EMAIL = "mcf-buyer@fixture.test"
CART = {
    "items": {V1: 2, V2: 1},
    "email": EMAIL,
    "name": "Synthetic Buyer",
    "street": "1 Imaginary Lane",
    "suburb": "Example Bay",
    "state": "NSW",
    "postcode": "2000",
    "method": "mcf",
}


def sandbox(country="AU"):
    with patch.dict(
        os.environ,
        {
            "MCF_MODE": "sandbox",
            "MCF_SELLER_ID": "FIXTURE",
            **{
                "MCF_LWA_" + name: secrets.token_hex(18)
                for name in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")
            },
        },
        clear=True,
    ):
        return Config.load(True,country)


class TransportChecks(unittest.TestCase):
    def test_lwa_cache_concurrency_expiry_and_unauthorized_retry(self):
        cfg = sandbox()
        issued, calls = [], []

        def send(req, timeout):
            self.assertEqual(timeout, 10)
            if req.full_url == TOKEN_URL:
                form = parse_qs(req.data.decode())
                self.assertEqual(form["grant_type"], ["refresh_token"])
                self.assertEqual(form["refresh_token"], [cfg.credentials[2]])
                issued.append(secrets.token_hex(16))
                return 200, {"access_token": issued[-1], "expires_in": 3600}
            calls.append(req.full_url)
            self.assertEqual(req.get_header("X-amz-access-token"), issued[-1])
            self.assertTrue(req.full_url.startswith("https://sandbox.sellingpartnerapi-fe.amazon.com/"))
            if len(calls) == 1:
                raise Problem("unauthorized")
            return 200, {}

        api = Amazon(cfg, send)
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(len(set(pool.map(lambda _: api.token(), range(25)))), 1)
        self.assertEqual(len(issued), 1)
        api.expires = 0
        api.preview({})
        self.assertEqual(len(issued), 3)
        self.assertTrue(all(secret not in repr(cfg) for secret in cfg.credentials))

    def test_operations_inventory_pagination_and_sandbox_endpoints(self):
        requests = []

        def send(req, timeout):
            url = urlsplit(req.full_url)
            if req.full_url == TOKEN_URL:
                return 200, {"access_token": secrets.token_hex(20), "expires_in": 3600}
            requests.append((req.get_method(), url.path, parse_qs(url.query)))
            if url.path.endswith("/summaries"):
                return 200, {
                    "payload": {
                        "granularity": {"granularityId": api.cfg.market, "granularityType": "Marketplace"},
                        "inventorySummaries": [{"sellerSku": "Puzzle"}],
                    },
                    "pagination": {"nextToken": "next"} if len(requests) == 1 else {},
                }
            return (202 if req.get_method() == "PUT" else 200), {}

        api = Amazon(sandbox(), send)
        product = Permit(V1, "Puzzles", "a" * 64, "Puzzle", "B000000001", "Sky puzzle")
        self.assertEqual(len(api.inventory([product])), 2)
        query = requests[0][2]
        self.assertEqual(query["details"], ["true"])
        self.assertEqual(query["marketplaceIds"], [api.cfg.market])
        self.assertEqual(query["sellerSkus"], ["Puzzle"])
        self.assertEqual(requests[1][2]["nextToken"], ["next"])
        api.preview({})
        api.create({})
        api.get("FF-1")
        api.cancel("FF-1")
        self.assertEqual(
            [(m, p) for m, p, _ in requests[2:]],
            [
                ("POST", OUTBOUND + "/previews"),
                ("POST", OUTBOUND + "/orders"),
                ("GET", OUTBOUND + "/orders/FF-1"),
                ("PUT", OUTBOUND + "/orders/FF-1/cancel"),
            ],
        )
        self.assertEqual(requests[-2][2], {"shipments": ["INCLUDE"]})

    def test_transport_errors_never_include_response_body_or_secrets(self):
        marker = secrets.token_hex(30)
        limited = Message()
        limited["Retry-After"] = "13"
        errors = [
            (TimeoutError(marker), "network"),
            (
                urllib.error.HTTPError(TOKEN_URL, 429, marker, limited, io.BytesIO(marker.encode())),
                "rate_limit",
            ),
            (urllib.error.HTTPError(TOKEN_URL, 403, marker, Message(), io.BytesIO()), "permission"),
        ]
        for error, code in errors:
            with patch("urllib.request.build_opener") as opener, self.assertRaises(Problem) as caught:
                opener.return_value.open.side_effect = error
                exchange(None, 7)
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn(marker, str(caught.exception))
            if code == "rate_limit":
                self.assertEqual(caught.exception.delay, 13)

    def test_configuration_refuses_unsafe_modes(self):
        for env in (
            {"MCF_MODE": "production"},
            {"MCF_MODE": "sandbox"},
            {"MCF_REGION": "na"},
            {"MCF_TIMEOUT_SECONDS": "0"},
            {"MCF_MODE": "prod"},
            {"MCF_EMAIL_ENABLED": "1"},
            {"MCF_PRODUCTION_ENABLED": "1"},
            {"MCF_REGION": "other-host.example"},
        ):
            with patch.dict(os.environ, env, clear=True), self.assertRaises(ValueError):
                Config.load(True)
        with patch.dict(os.environ, {}, clear=True):
            cfg = Config.load(True)
            self.assertEqual(cfg.mode, "disabled")
            with self.assertRaises(RuntimeError):
                _ = cfg.endpoint
            with self.assertRaises(ValueError):
                Amazon(cfg)
        for region, marketplace in [("na", "ATVPDKIKX0DER"), ("eu", "A1F83G8C2ARO7P")]:
            cfg = replace(sandbox(), region=region, market=marketplace)
            self.assertIn("sandbox.sellingpartnerapi-" + region, cfg.endpoint)

    def test_participation_check_fails_closed_and_is_bound_to_token(self):
        calls = []
        entry: dict[str, dict] = {
            "marketplace": {"id": "A39IBJ37TRP1C6", "countryCode": "AU", "defaultCurrencyCode": "AUD"},
            "participation": {"isParticipating": True, "hasSuspendedListings": True},
        }

        def send(req, timeout):
            if req.full_url == TOKEN_URL:
                return 200, {"access_token": secrets.token_hex(16), "expires_in": 3600}
            calls.append(urlsplit(req.full_url).path)
            return 200, {"payload": [entry]}

        api = Amazon(sandbox(), send)
        with self.assertRaisesRegex(Problem, "merchant_inactive"):
            api.verify_marketplace(api.token())
        entry["participation"]["hasSuspendedListings"] = False
        api.verify_marketplace(api.token())
        api.verify_marketplace(api.token())
        self.assertEqual(calls, [PARTICIPATIONS] * 2)
        entry["marketplace"]["id"] = "OTHER"
        api.expires = 0
        with self.assertRaisesRegex(Problem, "merchant_inactive"):
            api.verify_marketplace(api.token())
        self.assertEqual(len(calls), 3)


class Workflow(security_checks.StorefrontFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.enterClassContext(
            patch("mcf.spapi.urllib.request.build_opener", side_effect=AssertionError("network forbidden"))
        )

    def setUp(self):
        path = self.directory / (self._testMethodName + ".sqlite3")
        self.assertEqual(self.import_demo(path).returncode, 0)
        self.enterContext(patch.object(self.app, "DB_PATH", path))
        entries = []
        with closing(self.app.connect()) as db, db:
            for n, (variant, category, name) in enumerate(
                ((V1, "Puzzles", "Sky puzzle"), (V2, "Plush Toys", "Blue plush bear")), 1
            ):
                db.execute(
                    """INSERT INTO products(id,name,category,series,description,price,image,feature)
                              VALUES (?,?,?,'Junior','Sample',1200,'/fixture.webp','Sample')""",
                    (variant, name, category),
                )
                db.execute(
                    "INSERT INTO variants VALUES (?,?,'Standard',?,1200,0,1)",
                    (variant, variant, "SHOP-" + str(n)),
                )
                entries.append(
                    {
                        "variant": variant,
                        "category": category,
                        "fingerprint": digest(candidate(db, variant)),
                        "sellerSku": "SELLER-" + str(n),
                        "asin": "B00000000" + str(n),
                        "title": name,
                    }
                )
        self.entries = entries
        self.allow = self.directory / "approvals.json"
        self.allow.write_text(json.dumps(entries))
        self.enterContext(
            patch.dict(os.environ, self.env | {"MCF_MODE": "mock", "MCF_APPROVALS_FILE": str(self.allow)}, clear=True)
        )
        self.svc = Service(Config.load(True), self.app.connect)
        self.enterContext(patch.object(self.app, "MCF", self.svc))
        self.admin = self.sign_in()
        for item in entries:
            self.control("enable", item["variant"])
        self.assertTrue(self.svc.tick())
        self.assertEqual(self.get("mcf", self.admin)["mappings"][0]["available"], 25)

    def post(self, route, body, cookie=None, status=200):
        code, headers, result = self.request("/api/" + route, body, cookie=cookie)
        self.assertEqual(code, status, route)
        self.assertEqual(headers["cache-control"], "no-store")
        return json.loads(result)

    def get(self, route, cookie=None):
        code, headers, result = self.request("/api/" + route, cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(headers["cache-control"], "no-store")
        return json.loads(result)

    def control(self, action, target="", status=200):
        return self.post("mcf", {"action": action, "id": target}, self.admin, status)

    def purchase(self, owner=None, pay=True):
        quote = self.post("checkout-quote", CART)
        self.assertEqual(quote["shipping"], 750)
        self.assertEqual(quote["total"], 4350)
        self.assertIn("latest", quote["estimate"])
        self.assertNotIn("SELLER-", json.dumps(quote))
        result = self.post("checkout", dict(CART, expected=quote), owner)
        token = result["tracking"]
        if pay:
            self.post("demo-pay", {"token": token, "outcome": "approve"})
        with closing(self.app.connect()) as db:
            ref = db.execute("SELECT id FROM orders WHERE tracking=?", (token,)).fetchone()[0]
        return ref, token, quote

    def run_order(self):
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE mcf_jobs SET due=0 WHERE kind='order' AND due IS NOT NULL")
        self.assertTrue(self.svc.tick())

    def test_checkout_to_delivery_partial_packages_and_customer_privacy(self):
        owner = self.sign_in(EMAIL, secrets.token_hex(16), signup=True)
        ref, token, _ = self.purchase(owner)
        for state in ("processing", "processing", "partially shipped", "shipped", "delivered"):
            self.run_order()
            self.assertEqual(self.get("orders", owner)["orders"][0]["state"], state)
        private = self.get("orders", owner)["orders"][0]
        self.assertEqual(len(private["shipments"]), 2)
        self.assertTrue(all(s["packages"][0]["number"] for s in private["shipments"]))
        for caller in (None, self.sign_in("another@fixture.test", secrets.token_hex(16), signup=True)):
            public = self.get("track?token=" + token, caller)
            self.assertNotIn("shipments", public)
            self.assert_absent(
                json.dumps(public).encode(), [EMAIL, token, CART["street"], "MOCK-", "SELLER-"]
            )
        dashboard = self.get("mcf", self.admin)
        self.assertEqual(dashboard["orders"][0]["ref"], ref)
        self.assertEqual(dashboard["orders"][0]["phase"], "closed")
        self.assert_absent(json.dumps(dashboard).encode(), [EMAIL, CART["street"], CART["name"], token])
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM mcf_mail").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT stock FROM variants WHERE id=?", (V1,)).fetchone()[0], 0)
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM admin_audit WHERE action='MCF enable'").fetchone()[0], 2
            )
        self.control("inventory")
        self.svc.tick()
        self.assertEqual(self.get("mcf", self.admin)["mappings"][0]["available"], 23)

    def test_production_settings_and_environment_isolation(self):
        settings = {
            "DEMO_MODE": "0",
            "MCF_MODE": "production",
            "MCF_PRODUCTION_ENABLED": "1",
            "MCF_FULFILLMENT_ROLE_APPROVED": "1",
            "MCF_SELLER_ID": "FIXTURE",
            "STRIPE_SECRET_KEY": "sk_live_" + secrets.token_hex(18),
            "MCF_APPROVALS_FILE": str(self.allow),
            **{
                "MCF_LWA_" + key: secrets.token_hex(20)
                for key in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")
            },
        }
        settings["MCF_VERIFIED_GRANT_SHA256"] = digest([
            "FIXTURE", "A39IBJ37TRP1C6", settings["MCF_LWA_CLIENT_ID"], settings["MCF_LWA_REFRESH_TOKEN"]
        ])
        with patch.dict(os.environ, settings, clear=True):
            with self.assertRaises(ValueError):
                Config.load(True)
            cfg = Config.load(False)
            for secret in cfg.credentials:
                self.assertNotIn(secret, repr(cfg))
            self.assertNotEqual(cfg.scope, self.svc.scope)
            with closing(self.app.connect()) as db, self.assertRaises(Problem):
                Service(cfg, self.app.connect).mapping(db, V1)
            os.environ["MCF_LWA_REFRESH_TOKEN"] = secrets.token_hex(20)
            with self.assertRaises(ValueError):
                Config.load(False)
        for field in settings:
            reduced = {k: v for k, v in settings.items() if k != field}
            with patch.dict(os.environ, reduced, clear=True), self.assertRaises(ValueError, msg=field):
                Config.load(False)

    def test_disabled_configuration_blocks_existing_permits_and_queue(self):
        _, token, _ = self.purchase(pay=False)
        with patch.dict(os.environ, {"MCF_MODE": "disabled"}):
            disabled = Service(Config.load(True), self.app.connect)
        with patch.object(self.app, "MCF", disabled):
            self.assertEqual(self.get("mcf", self.admin)["mode"], "disabled")
            self.assertFalse(disabled.tick())
            self.control("inventory", status=409)
            self.post("checkout-quote", CART, status=409)
            self.post("demo-pay", {"token": token, "outcome": "approve"}, status=409)
            self.assertNotIn('"mcf"', json.dumps(self.get("catalog")))
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["payment"], "pending")

    def test_expired_forged_and_redirected_estimates_cannot_create_orders(self):
        quote = self.post("checkout-quote", CART)
        with patch.object(self.svc.api, "preview") as preview:
            self.post("checkout", dict(CART, expected=dict(quote, checkoutKey=self.app.token())), status=409)
            self.post("checkout", dict(CART, street="3 New Street", expected=quote), status=409)
            with closing(self.app.connect()) as db, db:
                db.execute("UPDATE mcf_quotes SET expires=0")
            self.post("checkout", dict(CART, expected=quote), status=409)
            preview.assert_not_called()
        self.assertFalse(self.get("mcf", self.admin)["orders"])

    def test_local_and_parcel_orders_use_only_store_inventory(self):
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE variants SET stock=2 WHERE id=?", (V1,))
        for method, fee in (("local", 595), ("parcel", 995)):
            data = dict(CART, address="1 Imaginary Lane, Example Bay, NSW", method=method, items={V1: 1})
            quote = self.post("checkout-quote", data)
            self.assertEqual(quote["shipping"], fee)
            result = self.post("checkout", dict(data, expected=quote))
            self.post("demo-pay", {"token": result["tracking"], "outcome": "approve"})
            order = self.get("orders", self.admin)["orders"][0]
            self.post("fulfillment", {"id": order["id"], "action": "prepare"}, self.admin)
            if method == "parcel":
                self.post("fulfillment", {"id": order["id"], "action": "ship", "detail": "TEST-1"}, self.admin)
                self.assertEqual(self.get("orders", self.admin)["orders"][0]["carrier"], "TEST-1")
        self.assertFalse(self.svc.tick())
        self.assertFalse(self.get("mcf", self.admin)["orders"])
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute("SELECT stock FROM variants WHERE id=?", (V1,)).fetchone()[0], 0)
        self.assertEqual(self.get("mcf", self.admin)["mappings"][0]["available"], 25)

    def test_migration_restart_and_payment_cancellation_persist(self):
        ref, token, _ = self.purchase(pay=False)
        self.post("demo-pay", {"token": token, "outcome": "cancel"})
        self.assertEqual(self.import_demo(self.app.DB_PATH).returncode, 0)
        order = self.get("mcf", self.admin)["orders"][0]
        self.assertEqual((order["ref"], order["phase"], order["payment"]), (ref, "closed", "cancelled"))
        self.assertFalse(self.svc.tick())

    def test_multiple_packages_terminal_shortfall_and_private_provider_fields(self):
        ref, _, _ = self.purchase()
        self.run_order()
        self.svc.api.get(ref)
        result = self.svc.api.get(ref)
        order = result["order"]
        order["status"] = "COMPLETE_PARTIAL"
        shipment = order["shipments"][0]
        marker = secrets.token_hex(20)
        original = shipment["items"][0]
        shipment["items"] = [
            dict(original, amount={"unit": "EACHES", "value": "1"}, packageId=key) for key in ["A", "B"]
        ]
        shipment["packages"] = [
            {
                "packageId": key,
                "status": "DELIVERED",
                "tracking": {"amazon": {"trackingNumber": "PKG-" + key, "trackingUrl": marker}},
                "proofOfDelivery": marker,
            }
            for key in ["A", "B"]
        ]
        with patch.object(self.svc.api, "get", return_value=result):
            self.run_order()
        data = self.get("mcf", self.admin)
        self.assertNotIn(marker, json.dumps(data))
        stored = data["orders"][0]
        self.assertEqual(stored["state"], "partially shipped")
        self.assertEqual(stored["phase"], "closed")
        self.assertEqual([box["number"] for box in stored["shipments"][0]["packages"]], ["PKG-A", "PKG-B"])
        detail = self.get("orders", self.admin)["orders"][0]
        self.assertEqual(detail["shortfall"], [0, 1])
        refund = {"id": ref, "action": "partial_refund", "line": 1, "quantity": 1}
        for change in ({"restock": True}, {"quantity": 2}, {"line": 0}):
            self.post("fulfillment", refund | change, self.admin, 409)
        self.post("fulfillment", refund, self.admin)
        self.post("fulfillment", refund, self.admin, 409)
        self.assertEqual(self.get("orders", self.admin)["orders"][0]["refunded"], 1200)
        self.post("fulfillment", {"id": ref, "action": "refund"}, self.admin)
        self.assertEqual(self.get("orders", self.admin)["orders"][0]["payment"], "refunded")
        self.control("sync", ref, 409)

    def test_sync_requested_during_inventory_refresh_is_preserved(self):
        self.control("inventory")
        inventory = self.svc.api.inventory

        def delayed(permits):
            self.control("disable", V1)
            self.control("enable", V1)
            return inventory(permits)

        with patch.object(self.svc.api, "inventory", delayed):
            self.assertTrue(self.svc.tick())
        self.assertTrue(self.svc.tick())
        self.assertFalse(self.svc.tick())

    def test_recovered_snapshot_cannot_enqueue_pending_checkout(self):
        _, token, _ = self.purchase(pay=False)
        with patch.object(self.app, "RESTORED_DEMO", True):
            self.post("demo-pay", {"token": token, "outcome": "approve"}, status=409)
            self.post("checkout-quote", CART, status=409)
            self.assertEqual(self.request("/api/mcf", cookie=self.admin)[0], 409)
        self.assertFalse(self.svc.tick())
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["payment"], "pending")

    def test_fee_change_after_payment_stops_dispatch_and_allows_cancellation(self):
        ref, _, _ = self.purchase()
        preview = self.svc.api.preview

        def changed(body):
            data = preview(body)
            data["plannedShipments"][0]["offers"][0]["estimatedPrice"]["totalPrice"]["amount"] = "12.00"
            return data

        with patch.object(self.svc.api, "preview", changed), patch.object(self.svc.api, "create") as create:
            self.run_order()
            create.assert_not_called()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["error"], "fee_changed")
        self.control("cancel", ref)
        self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["state"], "cancelled")

    def test_duplicate_checkout_and_payment_and_concurrent_claim(self):
        ref, token, quote = self.purchase()
        self.post("checkout", dict(CART, expected=quote), status=409)
        self.post("demo-pay", {"token": token, "outcome": "approve"})
        with patch.object(self.svc.api, "create", wraps=self.svc.api.create) as create:
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda _: self.svc.tick(), range(4)))
            self.assertEqual(create.call_count, 1)
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM mcf_mock").fetchone()[0], 1)
        self.control("sync", ref)
        self.run_order()

    def test_review_blocks_automated_submission(self):
        from store import payments

        ref, _, _ = self.purchase()
        review = {"id": "prv_a", "payment_intent": "demo_" + ref}
        with closing(self.app.connect()) as db, db:
            payments.review(db, "review.opened", review)
        with patch.object(self.svc.api, "create", wraps=self.svc.api.create) as create:
            self.run_order()
            create.assert_not_called()
            with closing(self.app.connect()) as db, db:
                payments.review(db, "review.closed", review | {"closed_reason": "approved"})
            self.run_order()
            self.assertEqual(create.call_count, 1)

    def test_unpaid_and_declined_orders_never_queue(self):
        ref, token, _ = self.purchase(pay=False)
        self.post("demo-pay", {"token": token, "outcome": "decline"})
        self.control("sync", ref, 409)
        self.control("cancel", ref, 409)
        self.assertFalse(self.svc.tick())
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["phase"], "awaiting")

    def test_wrong_inventory_identity_low_stock_invalid_preview_and_fee_change(self):
        original = self.svc.api.inventory
        for update in (
            {"asin": "X000000000"},
            {"productName": "Different"},
            {"condition": "Used"},
            {"inventoryDetails": {"fulfillableQuantity": 1}},
        ):

            def wrong(permits, update=update):
                items = original(permits)
                items[0].update(update)
                return items

            with patch.object(self.svc.api, "inventory", wrong):
                self.post("checkout-quote", CART, status=409)
        invalid_offers: list[dict] = [
            {"plannedShipments": []},
            {"constraints": [{}]},
            {"plannedShipments": [{}]},
        ]
        for result in invalid_offers:
            with patch.object(self.svc.api, "preview", return_value=result):
                self.post("checkout-quote", CART, status=409)
        quote = self.post("checkout-quote", CART)
        quote["shipping"] = 0
        self.post("checkout", dict(CART, expected=quote), status=409)

    def test_inventory_mismatch_removes_storefront_offer_and_records_error_until_recovery(self):
        self.control("inventory")
        with patch.object(self.svc.api, "inventory", return_value=[]):
            self.assertTrue(self.svc.tick())
        report = self.get("mcf", self.admin)
        self.assertEqual(report["failures"][0]["error"], "identity_mismatch")
        self.assertTrue(all(not row["verified"] for row in report["mappings"]))
        self.assertNotIn('"mcf"', json.dumps(self.get("catalog")))
        self.control("inventory")
        self.assertTrue(self.svc.tick())
        self.assertFalse(self.get("mcf", self.admin)["failures"])
        self.assertIn('"mcf": 25', json.dumps(self.get("catalog")))

    def test_sandbox_client_with_injected_transport_from_checkout_to_tracking(self):
        # Exercise the actual request builder for every operation. No network, even for LWA.
        provider = self.svc.api
        cfg = replace(sandbox(), approvals=self.svc.cfg.approvals)
        calls = []

        def send(req, timeout):
            if req.full_url == TOKEN_URL:
                return 200, {"access_token": "fixture-access", "expires_in": 3600}
            self.assertEqual(urlsplit(req.full_url).hostname, "sandbox.sellingpartnerapi-fe.amazon.com")
            self.assertEqual(req.get_header("X-amz-access-token"), "fixture-access")
            path = urlsplit(req.full_url).path
            calls.append((req.get_method(), path))
            if path.endswith("/summaries"):
                return 200, {"payload": {
                    "granularity": {"granularityType": "Marketplace", "granularityId": cfg.market},
                    "inventorySummaries": provider.inventory(list(cfg.approvals.values())),
                }}
            if path.endswith("/previews"):
                return 200, provider.preview(json.loads(req.data))
            if path.endswith("/orders"):
                return 202, provider.create(json.loads(req.data))
            return 200, provider.get(path.rsplit("/", 1)[-1])

        self.svc = Service(cfg, self.app.connect)
        with patch.object(self.app, "MCF", self.svc), patch.object(self.svc.api, "send", send):
            for item in self.entries:
                self.control("enable", item["variant"])
            self.svc.tick()
            owner = self.sign_in(EMAIL, secrets.token_hex(16), signup=True)
            ref, token, _ = self.purchase(owner)
            for _ in range(4):
                self.run_order()
            self.assertEqual(calls.count(("POST", OUTBOUND + "/orders")), 1)
            self.assertEqual(calls.count(("GET", OUTBOUND + "/orders/" + ref)), 3)
            order = self.get("track?token=" + token, owner)
            self.assertEqual(order["state"], "shipped")
            self.assertEqual(len(order["shipments"]), 2)
            self.assert_absent(json.dumps(self.get("mcf", self.admin)).encode(), [*cfg.credentials, "fixture-access"])

    def test_unknown_restricted_mixed_tampered_and_invalid_addresses(self):
        with patch.object(self.svc.api, "preview") as preview:
            for changes in (
                {"postcode": "0000"},
                {"country": "US"},
                {"state": "OTHER"},
                {"street": "x"},
                {"name": "  "},
                {"suburb": "city\nname"},
                {"items": {V1: 1, "commander": 1}},
                {"items": {"unknown": 1}},
                {"items": {V1: True}},
                {"items": {V2: 0}},
            ):
                self.assertGreaterEqual(self.request("/api/checkout-quote", CART | changes)[0], 400)
            self.control("enable", "commander", 409)
            self.assertFalse(preview.called)
        self.allow.write_text(json.dumps([self.entries[0] | {"title": "Restricted puzzle"}]))
        with self.assertRaises(ValueError):
            Config.load(True)
        self.allow.write_text(json.dumps([*self.entries, self.entries[0]]))
        with self.assertRaises(ValueError):
            Config.load(True)
        self.control("disable", V1)
        self.post("checkout-quote", dict(CART, sellerSku="SELLER-1", eligible=True), status=409)

    def test_catalog_edit_after_payment_fails_closed(self):
        ref, _, _ = self.purchase()
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE products SET name='Other product' WHERE id=?", (V1,))
        with patch.object(self.svc.api, "create") as create:
            self.run_order()
            self.assertFalse(create.called)
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["error"], "ineligible")
        self.post("fulfillment", {"id": ref, "action": "prepare"}, self.admin, 409)

    def test_admin_only_and_no_client_provided_sku(self):
        for actor in (
            None,
            self.sign_in("driver@foamfield.test", "demo-driver"),
            self.sign_in(EMAIL, secrets.token_hex(16), signup=True),
        ):
            self.assertEqual(self.request("/api/mcf", cookie=actor)[0], 403)
            for action in ("enable", "disable", "cancel", "sync", "inventory"):
                self.post("mcf", {"id": V1, "action": action}, actor, 403)
        self.post("mcf", {"action": "submit", "sellerSku": "forged"}, self.admin, 409)
        self.assertNotIn("SELLER-", json.dumps(self.get("catalog")))

    def test_cancellation_before_submission_and_after_acceptance(self):
        first, _, _ = self.purchase()
        self.control("cancel", first)
        self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["remote"], "NOT_SUBMITTED")
        second, _, _ = self.purchase()
        self.run_order()
        self.control("cancel", second)
        self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["phase"], "cancel_sent")
        self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["state"], "cancelled")
        self.control("cancel", second, 409)

    def test_lost_create_reply_reconciles_on_restart_without_second_submission(self):
        ref, _, _ = self.purchase()
        original = self.svc.api.create

        def lost(body):
            original(body)
            raise Problem("network", True)

        with patch.object(self.svc.api, "create", lost):
            self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["phase"], "sending")
        self.svc = Service(self.svc.cfg, self.app.connect)
        with patch.object(self.svc.api, "create") as create:
            self.run_order()
            self.assertFalse(create.called)
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["ref"], ref)
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["phase"], "accepted")

    def test_missing_after_ambiguous_create_stops_resubmission(self):
        ref, _, _ = self.purchase()
        with patch.object(self.svc.api, "create", side_effect=Problem("network", True)) as create:
            for _ in range(6):
                self.run_order()
            order = self.get("mcf", self.admin)["orders"][0]
            self.assertEqual(order["error"], "manual_review")
            self.assertIsNone(order["due"])
            self.control("sync", ref)
            self.run_order()
            self.assertEqual([call.args[0]["orderId"] for call in create.call_args_list], [ref, ref])

    def test_refused_cancellation_continues_tracking(self):
        ref, _, _ = self.purchase()
        self.run_order()
        self.run_order()
        self.control("cancel", ref)
        self.run_order()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["phase"], "cancel_rejected")
        with patch.object(self.svc.api, "cancel") as cancel:
            self.run_order()
            self.run_order()
            cancel.assert_not_called()
        self.assertEqual(self.get("mcf", self.admin)["orders"][0]["state"], "delivered")

    def test_backoff_lease_recovery_and_redacted_errors(self):
        self.purchase()
        self.assertIsNotNone(self.svc.claim())
        self.assertIsNone(self.svc.claim())
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE mcf_jobs SET until_time=0")
        with patch.object(self.svc.api, "inventory", side_effect=Problem("rate_limit", True, 40)):
            self.run_order()
        job = self.get("mcf", self.admin)["failures"][0]
        self.assertGreaterEqual(job["due"], int(time.time()) + 38)
        self.assertFalse(self.svc.tick())
        marker = secrets.token_hex(20)
        with patch.object(self.svc.api, "inventory", side_effect=RuntimeError(marker)):
            self.run_order()
        report = self.get("mcf", self.admin)
        self.assertEqual(report["failures"][0]["attempts"], 2)
        self.assertNotIn(marker, json.dumps(report))

    def test_verified_live_webhook_required_and_replay_safe(self):
        ref, _, _ = self.purchase(pay=False)
        secret = secrets.token_hex(24)
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE orders SET session='session-fixture' WHERE id=?", (ref,))
        obj = {
            "id": "session-fixture",
            "payment_status": "paid",
            "currency": "aud",
            "amount_total": 4350,
            "payment_intent": "fixture",
            "metadata": {"order_id": ref},
            "livemode": True,
        }

        def webhook(obj, live=True):
            raw = json.dumps(
                {"type": "checkout.session.completed", "livemode": live, "data": {"object": obj}}
            ).encode()
            ts = str(int(time.time()))
            sig = hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
            with closing(self.app.connect()) as db, db:
                return self.app.webhook(db, raw, "t=" + ts + ",v1=" + sig)

        with (
            patch.object(self.app, "DEMO", False),
            patch.object(self.app, "WEBHOOK_SECRET", secret),
            patch.object(self.svc, "cfg", replace(self.svc.cfg, mode="production")),
        ):
            with self.assertRaises(self.app.Failure):
                webhook(obj, False)
            with self.assertRaises(self.app.Failure):
                webhook(dict(obj, amount_total=1))
            self.assertFalse(self.svc.tick())
            webhook(obj)
            webhook(obj)
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM mcf_jobs WHERE kind='order'").fetchone()[0], 1)

    def test_mail_transport_does_not_share_tracking_or_address(self):
        ref, token, _ = self.purchase()
        with closing(self.app.connect()) as db, db:
            doc = self.app.cms.applied(db)
            doc["brand"]["name"] = "Blue Coast"
            db.execute("UPDATE cms_versions SET document=? WHERE id=1", (json.dumps(doc),))
            doc["brand"]["name"] = "Unpublished"
            draft = self.app.cms.version(db, doc, "Draft", "Test")
            db.execute("UPDATE cms_state SET draft=?", (draft,))
        smtp = ("smtp.example.test", "mock", secrets.token_hex(12), "sender@fixture.test")
        with patch.object(self.svc, "cfg", replace(self.svc.cfg, smtp=smtp)):
            for _ in range(3):
                self.run_order()
            with patch("mcf.service.smtplib.SMTP_SSL") as transport:
                self.svc.tick()
                self.svc.tick()
            sender = transport.return_value.__enter__.return_value.send_message
            self.assertEqual(sender.call_count, 1)
            message = sender.call_args.args[0]
            self.assertEqual(str(message["To"]), EMAIL)
            self.assertEqual(str(message["Subject"]), "Blue Coast shipment update")
            self.assert_absent(message.get_content().encode(), (token, CART["street"], ref, smtp[2]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
