"""Disposable order tests. No external merchant, card, carrier or email traffic."""

import hmac
import json
import os
from unittest.mock import patch

from checks.market_checks import CART, RULE, SKU, ZONE, USFixture
from store import authorize, carrier, eligibility

OPAQUE = {
    "dataDescriptor": "COMMON.ACCEPT.INAPP.PAYMENT",
    "dataValue": "fake_payment_token_used_only_in_automated_tests",
}
ENV = {
    "PAYMENT_GATEWAY": "authorize",
    "ANET_MODE": "sandbox",
    "ANET_LOGIN_ID": "local",
    "ANET_TRANSACTION_KEY": "private-test",
    "ANET_CLIENT_KEY": "fake-public",
    "ANET_SIGNATURE_KEY": "12" * 64,
    "APPROVED_SKUS": "TEST-CUBE",
}


def response(number, code="1", avs="Y"):
    return {
        "transactionResponse": {
            "transId": number,
            "responseCode": code,
            "avsResultCode": avs,
            "cvvResultCode": "M",
        }
    }


class ReleaseChecks(USFixture):
    def test_service_controls_and_consent(self):
        self.ops(
            "market", self.review(stateAges="MA 21", age=18, hazmat="on", adult="on")
        )
        for method in ("mcf", "local", "parcel"):
            self.call(
                "checkout-quote",
                CART | {"ageConfirmation": "21", "method": method},
                403,
            )
        self.ops("market", ZONE | {"ground": "on", "adult": "on"})
        self.call("checkout-quote", CART | {"ageConfirmation": "18"}, 403)
        cart = CART | {"ageConfirmation": "21"}
        self.call("checkout-quote", cart | {"termsAccepted": "no"}, 403)
        with patch.dict(os.environ, SHIPPO_TOKEN="shippo_test_placeholder"):
            q = self.call("checkout-quote", cart)
        self.assertTrue(q["items"][0]["groundOnly"] and q["items"][0]["adultSignature"])
        self.call("checkout", cart | {"expected": q, "termsAccepted": False}, 403)
        self.call("checkout", cart | {"expected": q, "termsVersion": "old"}, 409)
        self.call("checkout", cart | {"expected": q})
        self.assertEqual(
            self.db.execute("SELECT age FROM acceptance").fetchone()[0], 21
        )
        with patch.object(self.app, "DEMO", False), patch.dict(os.environ, ENV):
            os.environ.pop("SPECIAL_SALES_AUTHORIZED", None)
            self.call("checkout-quote", cart, 403)
            self.ops("market", self.review(restricted="on"))
            self.call("checkout-quote", cart, 403)

    def test_flagged_quote_and_zone_requirements_outside_demo(self):
        self.ops("tax", RULE)
        self.ops(
            "market", self.review(route="special", restricted="on", stateAges="MA 21")
        )
        cart = CART | {"ageConfirmation": "21"}
        with (
            patch.object(self.app, "DEMO", False),
            patch.dict(os.environ, ENV, SHIPPO_TOKEN="shippo_test_fixture"),
        ):
            os.environ.pop("SPECIAL_SALES_AUTHORIZED", None)
            self.call("checkout-quote", cart, 403)
            os.environ["SPECIAL_SALES_AUTHORIZED"] = "1"
            for method in ("local", "mcf"):
                self.call("checkout-quote", cart | {"method": method}, 403)
            self.call("checkout-quote", cart)
            self.call("checkout-quote", cart | {"ageConfirmation": "18"}, 403)
            for flag, reason in (
                ("hazmat", "ground service"),
                ("adult", "Adult signature"),
            ):
                self.ops("market", self.review(route="special", **{flag: "on"}))
                error = self.call("checkout-quote", cart, 403)
                self.assertIn(reason, error["error"])
            self.ops("market", self.review(route="special", hazmat="on", adult="on"))
            self.ops("market", ZONE | {"ground": "on", "adult": "on"})
            self.assertEqual(self.call("checkout-quote", cart)["zone"], ZONE["name"])

    def test_flagged_destinations_rechecked_on_release(self):
        self.enterContext(patch.dict(os.environ, SPECIAL_SALES_AUTHORIZED="1"))
        data = self.gateway(
            route="special",
            restricted="on",
            denyStates="NY",
            denyZips="02109",
            denyCities="MA Cambridge",
        )
        self.transport.return_value = response("123")
        self.call("checkout", data)
        order = self.db.execute("SELECT * FROM orders").fetchone()
        items = json.loads(order["items"])
        oid = order["id"]
        self.assertTrue(eligibility.release(self.db, items, False, oid))
        # Keep the review revision unchanged so only the address can cause a denial.
        for state, city, zip_code in (
            ("NY", "New York", "10001"),
            ("MA", "Boston", "02109"),
            ("MA", "Cambridge", "02139"),
        ):
            with self.subTest(state=state, city=city, zip_code=zip_code):
                denied = CART | {"state": state, "suburb": city, "postcode": zip_code}
                error = self.call("checkout-quote", denied, 403)
                self.assertIn("cannot be sold to this destination", error["error"])
                with self.db as db:
                    db.execute(
                        "UPDATE orders SET postcode=? WHERE id=?", (zip_code, oid)
                    )
                    db.execute(
                        "UPDATE shipping_addresses SET state=?,city=? WHERE oid=?",
                        (state, city, oid),
                    )
                self.assertFalse(eligibility.release(self.db, items, False, oid))

    def test_mixed_order_refuses_shippo_and_keeps_manual_tracking(self):
        self.enterContext(patch.dict(os.environ, SPECIAL_SALES_AUTHORIZED="1"))
        with self.db as db:
            db.execute(
                "INSERT INTO variants VALUES('book',?,'Paper','BOOK',500,3,1)", (SKU,)
            )
        self.ops("market", self.review("book"))
        self.gateway(route="special", restricted="on")
        self.enterContext(
            patch.dict(
                os.environ,
                APPROVED_SKUS="TEST-CUBE,BOOK",
                SHIPPO_TOKEN="shippo_live_fixture",
                SHIPPO_LIVE="1",
            )
        )
        cart = CART | {"items": {"book": 1, SKU: 1}}
        quote = self.call("checkout-quote", cart)
        self.transport.return_value = response("123")
        self.call("checkout", cart | {"expected": quote, "opaqueData": OPAQUE})
        oid = self.db.execute("SELECT id FROM orders").fetchone()[0]
        # Even with a valid rate, a restricted-only line has no automatic label.
        with self.db as db:
            db.execute(
                """INSERT INTO shipment_quotes VALUES(
                   'fixture',?,'outbound','Example',500,'USD',unixepoch()+600)""",
                (oid,),
            )
        with patch.object(carrier, "request") as shippo:
            error = self.ops(
                "dispatch", {"id": oid, "action": "label", "rate": "fixture"}, 409
            )
            self.assertEqual(
                error["error"],
                "Ship with the approved hazmat carrier and add tracking manually.",
            )
            self.assertFalse(
                self.db.execute("SELECT 1 FROM shipping_attempts").fetchone()
            )
            manual = {
                "action": "dispatch",
                "id": oid,
                "tracking": "TEST42",
                "carrier": "Example",
            }
            with patch.dict(os.environ, SPECIAL_SALES_AUTHORIZED="0"):
                self.ops("parcels", manual, 403)
            self.ops("parcels", manual)
            shippo.assert_not_called()
        self.assertEqual(self.ops("parcels")["events"][0]["tracking"], "TEST42")
        self.assertEqual(
            self.db.execute("SELECT state FROM orders").fetchone()[0], "shipped"
        )

    def test_state_minimum_and_product_warning(self):
        self.ops("market", self.review(prop65="on"), 400)
        self.ops("market", self.review(stateAges="XX 21"), 400)
        self.ops(
            "market",
            self.review(stateAges="MA 21", age=18, prop65="on", warning="Test warning"),
        )
        self.call("checkout-quote", CART | {"ageConfirmation": "18"}, 403)
        self.call("checkout-quote", CART | {"ageConfirmation": "21"})
        self.call(
            "checkout-quote",
            CART
            | {
                "state": "NY",
                "postcode": "10001",
                "suburb": "New York",
                "ageConfirmation": "18",
            },
        )

    def test_proxy_limit_and_monitor_token(self):
        self.enterContext(
            patch.object(self.app, "MONITOR", self.app.store.ops.Monitor())
        )
        header = {"X-Store-Client-IP": "127.0.0.1"}
        for n in range(21):
            self.assertEqual(
                self.request("/internal/login-limit", headers=header)[0],
                200 if n < 20 else 429,
            )
        with patch.dict(os.environ, METRICS_TOKEN="m" * 40):
            self.assertEqual(self.request("/api/metrics")[0], 403)
            self.assertEqual(
                self.request(
                    "/api/metrics", headers={"Authorization": "Bearer " + "m" * 40}
                )[0],
                200,
            )
            self.assertEqual(
                self.request(
                    "/api/operations/market",
                    headers={"Authorization": "Bearer " + "m" * 40},
                )[0],
                403,
            )

    def gateway(self, **review):
        self.ops("market", self.review(**review))
        self.ops("tax", RULE | {"rate": "0"})
        self.enterContext(patch.dict(os.environ, ENV))
        self.enterContext(patch.object(self.app, "DEMO", False))
        self.enterContext(patch.object(self.app, "ANET", True))
        with self.db as db:
            db.execute("DELETE FROM payment_environment")
            authorize.bind(db, True)
        self.transport = self.enterContext(patch.object(authorize, "request"))
        self.assertNotIn("private-test", str(self.call("catalog")))
        self.assertIn(
            "https://jstest.authorize.net",
            self.request("/checkout")[1]["content-security-policy"],
        )
        self.assertNotIn("jstest", self.request("/")[1]["content-security-policy"])
        return CART | {
            "expected": self.call("checkout-quote", CART),
            "opaqueData": OPAQUE,
        }

    def purchase(self):
        data = self.gateway()
        self.transport.return_value = response("123")
        self.call("checkout", data)
        self.call("checkout", data, 409)
        self.assertEqual(self.transport.call_count, 1)
        body = self.transport.call_args.kwargs["transactionRequest"]
        self.assertEqual(body["amount"], "29.95")
        self.assertEqual(body["payment"]["opaqueData"], OPAQUE)
        self.assertNotIn(OPAQUE["dataValue"], "\n".join(self.db.iterdump()))
        self.oid = body["order"]["invoiceNumber"]
        self.sale = {
            "transId": "123",
            "transactionType": "authCaptureTransaction",
            "authAmount": "29.95",
            "order": {"invoiceNumber": self.oid},
            "transactionStatus": "settledSuccessfully",
            "payment": {"creditCard": {"cardNumber": "XXXX0001"}},
            "AVSResponse": "Y",
            "cardCodeResponse": "M",
        }

    def test_decline_bad_token_avs_and_failure_hold(self):
        data = self.gateway()
        self.call("checkout", data | {"opaqueData": {}}, 400)
        self.transport.assert_not_called()
        self.transport.return_value = response("0", "2")
        self.call("checkout", data, 402)
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id=?", (SKU,)).fetchone()[
                0
            ],
            50,
        )
        self.transport.return_value = response("123", "1", "N")
        self.call(
            "checkout", data | {"expected": self.call("checkout-quote", CART)}, 409
        )
        self.assertTrue(
            self.db.execute(
                "SELECT 1 FROM payment_reviews WHERE status='review'"
            ).fetchone()
        )
        self.assertFalse(
            self.db.execute("SELECT 1 FROM orders WHERE payment='paid'").fetchone()
        )

    def test_void_and_dispute(self):
        self.purchase()
        case = {
            "action": "dispute",
            "reference": "QA",
            "id": self.oid,
            "status": "dispute",
            "notes": "test",
            "due": "2030-01-02",
        }
        self.ops("payments", case)
        self.ops("dispatch", {"action": "bulk", "orders": self.oid}, 409)
        self.ops("payments", case | {"status": "approved"})
        self.transport.side_effect = [
            {
                "transaction": self.sale
                | {"transactionStatus": "capturedPendingSettlement"}
            },
            response("123"),
        ]
        self.call("fulfillment", {"id": self.oid, "action": "refund"}, admin=True)
        self.assertEqual(
            self.transport.call_args.kwargs["transactionRequest"]["transactionType"],
            "voidTransaction",
        )
        self.assertEqual(
            self.db.execute("SELECT payment FROM orders").fetchone()[0], "refunded"
        )

    def test_full_and_partial_refund_webhook_reconciliation(self):
        self.purchase()
        with self.db as db:
            db.execute("UPDATE orders SET state='delivered',return_reason='Return'")
        credits: list[dict] = []
        for remote, amount in (("234", "10.00"), ("345", "19.95")):
            self.transport.reset_mock()
            self.transport.side_effect = [{"transaction": self.sale}, response(remote)]
            action = (
                {"action": "partial_refund", "line": 0, "quantity": 1, "balance": "0"}
                if not credits
                else {"action": "refund"}
            )
            self.call("fulfillment", action | {"id": self.oid}, admin=True)
            body = self.transport.call_args.kwargs["transactionRequest"]
            self.assertEqual(body["amount"], amount)
            tx = {
                "transId": remote,
                "transactionType": "refundTransaction",
                "order": body["order"],
                "authAmount": amount,
                "transactionStatus": "refundSettledSuccessfully",
                "refTransId": "123",
            }
            credits.append({"transaction": tx})
            self.transport.side_effect = None
            self.transport.return_value = credits[-1]
            event = {
                "notificationId": "test-" + remote,
                "eventType": "net.authorize.payment.refund.created",
                "payload": {"id": remote},
            }
            signature = hmac.new(
                bytes.fromhex(ENV["ANET_SIGNATURE_KEY"]),
                json.dumps(event).encode(),
                "sha512",
            ).hexdigest()
            self.call("authorize/webhook", event, 403)
            for _ in range(2):
                status, _, raw = self.request(
                    "/api/authorize/webhook",
                    event,
                    headers={"X-ANET-Signature": "sha512=" + signature},
                )
                self.assertEqual(status, 200, raw)
        self.transport.side_effect = [{"transaction": self.sale}, *credits]
        self.ops("payments", {"action": "other", "id": self.oid}, 400)
        self.ops("payments", {"action": "check", "id": self.oid})
        result = self.ops("payments")["orders"][0]
        self.assertEqual(
            (result["status"], result["refunded"], result["payment"]),
            ("matched", 2995, "refunded"),
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM documents WHERE kind='CN'"
            ).fetchone()[0],
            2,
        )

    def test_unknown_gateway_result_never_double_charges(self):
        data = self.gateway()
        self.transport.side_effect = authorize.Invalid("Simulated outage", 503)
        self.call("checkout", data, 503)
        self.call("checkout", data, 409)
        self.call(
            "checkout", data | {"expected": self.call("checkout-quote", CART)}, 409
        )
        self.assertEqual(self.transport.call_count, 1)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM orders").fetchone()[0], 1
        )
