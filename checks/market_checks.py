"""US checkout, settlement and delivery in isolated local stores."""

import hmac
import io
import json
import os
import time
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

from checks.security_checks import StorefrontFixture
from mcf.config import Config, Permit, digest
from mcf.service import Service, candidate
from store import eligibility, finance, market, payments, tax, workspace
from store.common import Invalid

SKU = "toy-" + "9" * 20
DEST = {
    "street": "1 Example Way",
    "suburb": "Boston",
    "state": "MA",
    "postcode": "02108-1234",
}
CART = DEST | {
    "termsAccepted": "on",
    "name": "Test Customer",
    "email": "buyer@demo.test",
    "items": {SKU: 2},
    "method": "parcel",
}
RULE = {
    "action": "add",
    "state": "MA",
    "rate": "8.875",
    "name": "Test only",
    "delivery": 1,
}
ZONE = {
    "action": "zone",
    "states": "MA",
    "low": "02108",
    "high": "02109",
    "method": "parcel",
    "name": "Central",
    "fee": "3.25",
    "threshold": "30",
}


class USFixture(StorefrontFixture):
    market = "US"

    def setUp(self):
        self.path = self.directory / (self._testMethodName + ".sqlite3")
        self.assertEqual(self.import_demo(self.path).returncode, 0)
        self.enterContext(patch.object(self.app, "DB_PATH", self.path))
        self.admin = self.sign_in()
        self.db = self.enterContext(closing(self.app.connect()))
        with self.db as db:
            db.execute(
                """INSERT INTO products(id,name,category,series,price,image,description,feature)
                        VALUES(?,'Test puzzle','Puzzles','Examples',1000,'/fixture.webp','Sample','Paper')""",
                (SKU,),
            )
            db.execute(
                "INSERT INTO variants VALUES(?,?,'Standard','TEST-CUBE',1000,50,1)",
                (SKU, SKU),
            )

    def call(self, path, data=None, status=200, admin=False):
        code, _, raw = self.request(
            "/api/" + path, data, cookie=self.admin if admin else None
        )
        self.assertEqual(code, status, raw[:300])
        return json.loads(raw)

    def ops(self, path, data=None, status=200):
        return self.call("operations/" + path, data, status, True)

    def review(self, variant=SKU, **options):
        rule = eligibility.reviews(self.db)[variant]
        return {
            "action": "review",
            "variant": variant,
            "identity": rule["identity"],
            "revision": rule["revision"],
            "route": "store",
            "age": 0,
        } | options


class USChecks(USFixture):
    def test_territories_mixed_cart_and_age_enforced_on_both_requests(self):
        saved = self.review(age=21, denyStates="MA")
        self.call("operations/market", saved, 403)
        self.ops("market", self.review(denyStates="ZZ"), 400)
        self.ops("market", self.review(denyCities="Boston"), 400)
        self.ops("market", self.review(denyCities="MA Bostonnn"), 400)
        self.ops("market", self.review(denyZips="0210"), 400)
        self.ops("market", saved)
        self.ops("market", saved, 409)
        cart = CART | {"ageConfirmation": "21"}
        for method in ("local", "parcel", "mcf"):
            self.call("checkout-quote", cart | {"method": method}, 403)
        self.ops("market", self.review(denyCities="ma bOsToN", age=21))
        for city in ("Boston", "Somerville", "BOSTON"):
            self.call("checkout-quote", cart | {"suburb": city}, 403)
        self.ops("market", self.review(denyZips="02108"))
        self.call("checkout-quote", cart, 403)
        self.ops(
            "market",
            self.review(age=21, warning="Example notice", denyCities="MA Cambridge"),
        )
        for value in (None, False, True, "18", "on"):
            self.call("checkout-quote", CART | {"ageConfirmation": value}, 403)
        self.call("checkout-quote", cart | {"suburb": "Unknown"}, 403)
        self.call("checkout-quote", cart | {"method": "mcf"}, 403)
        quote = self.call("checkout-quote", cart)
        self.call("checkout", CART | {"expected": quote}, 403)
        with self.db as db:
            db.execute(
                "INSERT INTO variants VALUES('book',?,'Paper','BOOK',500,3,1)", (SKU,)
            )
        self.ops("market", self.review("book", route="special"))
        self.call("checkout-quote", cart | {"items": {SKU: 1, "book": 1}}, 403)
        self.ops("market", self.review(route="hold"))
        self.call("checkout", cart | {"expected": quote}, 403)
        self.assertFalse(self.db.execute("SELECT 1 FROM orders").fetchone())

    def test_approval_revocation_halts_paid_dispatch(self):
        self.ops("market", self.review(age=18))
        cart = CART | {"ageConfirmation": "18"}
        result = self.call(
            "checkout", cart | {"expected": self.call("checkout-quote", cart)}
        )
        self.call("demo-pay", {"token": result["tracking"]})
        order = self.db.execute("SELECT * FROM orders").fetchone()
        self.assertEqual(json.loads(order["items"])[0]["ageConfirmed"], 18)
        public = self.call("track?token=" + result["tracking"])
        self.assertNotIn("ageConfirmed", public["items"][0])
        self.assertNotIn("saleReview", public["items"][0])
        self.ops("market", self.review(route="special"))
        self.ops("dispatch", {"action": "bulk", "orders": order["id"]}, 409)
        self.call(
            "fulfillment",
            {"action": "ship", "id": order["id"], "detail": "Test"},
            403,
            True,
        )
        self.ops(
            "dispatch", {"action": "rates", "kind": "outbound", "id": order["id"]}, 409
        )
        self.assertFalse(self.db.execute("SELECT 1 FROM shipment_quotes").fetchone())
        self.call("fulfillment", {"action": "refund", "id": order["id"]}, 200, True)

        report = self.ops("tax")["byState"][0]
        self.assertEqual(
            (
                report["state"],
                report["invoices"],
                report["sales"],
                report["credits"],
                report["tax"],
            ),
            ("MA", 1, 2995, 2995, 0),
        )

    def test_policy_placeholders_and_launch_controls(self):
        import cms

        templates = self.call("cms", admin=True)["pageTypes"]
        doc = cms.content.starter()
        for kind in ("privacy", "terms", "shipping", "returns"):
            p = templates[kind] | {
                "id": "page-" + kind,
                "status": "published",
                "approved": True,
            }
            doc["pages"].append(p)
            with self.assertRaisesRegex(cms.content.Invalid, "bracketed"):
                cms.eligible(self.db, doc, False)
            p["sections"][0]["description"] = "Reviewed fictional policy"
        cms.eligible(self.db, doc, False)
        confirmed = {
            "action": "setup",
            "days": 1,
            "insurance": "2099-01-01",
            "policies": "on",
            "providers": "on",
            "taxReview": "on",
        }
        self.ops("readiness", confirmed)
        with patch.object(cms, "applied", return_value=doc):
            workspace.require_live_sales(self.db)
            self.ops("tax", RULE)
            with self.assertRaises(Invalid):
                workspace.require_live_sales(self.db)
            self.ops("readiness", confirmed | {"insurance": "2001-01-01"})
            with self.assertRaises(Invalid):
                workspace.require_live_sales(self.db)

    def test_standard_order_notifications_and_tracking(self):
        self.ops("market", self.review())
        result = self.call(
            "checkout", CART | {"expected": self.call("checkout-quote", CART)}
        )
        self.call("demo-pay", {"token": result["tracking"]})
        path = "track?token=" + result["tracking"]
        order = self.call(path)
        self.ops(
            "parcels",
            {
                "action": "dispatch",
                "id": order["id"],
                "tracking": "TEST",
                "carrier": "Example",
            },
        )
        self.assertEqual(self.call(path)["state"], "shipped")
        kinds = [
            r[0]
            for r in self.db.execute(
                "SELECT kind FROM outbox WHERE recipient=? ORDER BY id",
                (CART["email"],),
            )
        ]
        self.assertEqual(kinds, ["order", "receipt", "shipment"])

    def test_unreviewed_changed_listings_and_live_preconditions(self):
        self.ops("tax", RULE)
        with (
            patch.object(self.app, "DEMO", False),
            patch.dict(os.environ, APPROVED_SKUS="TEST-CUBE"),
            patch.object(self.app, "STRIPE_KEY", "sk_test_example"),
        ):
            self.call("checkout-quote", CART, 403)
            self.ops("market", self.review())
            self.call("checkout-quote", CART)
            with patch.object(self.app, "STRIPE_KEY", "sk_live_example"):
                self.call("checkout-quote", CART, 409)
            with self.db as db:
                db.execute(
                    "UPDATE products SET description='Changed' WHERE id=?", (SKU,)
                )
            self.call("checkout-quote", CART, 403)
        self.assertIn("NY", market.uncovered_states(self.db))
        self.assertNotIn("MA", market.uncovered_states(self.db))
        self.assertEqual(len(self.ops("readiness")["missingPolicies"]), 4)
        self.ops(
            "readiness",
            {
                "action": "setup",
                "days": 1,
                "insurance": "2000-01-01",
                "policies": "on",
                "providers": "on",
                "taxReview": "on",
            },
        )
        with self.assertRaises(Invalid):
            workspace.require_live_sales(self.db)

    def test_wsgi_headers_origin_and_rate_limit(self):
        def request(address, supplied, origin, method="POST"):
            raw = json.dumps(
                {"email": "client@example.test", "password": "example-wrong"}
            ).encode()
            env = {
                "REQUEST_METHOD": method,
                "PATH_INFO": "/api/login",
                "REMOTE_ADDR": address,
                "HTTP_HOST": "localhost",
                "HTTP_ORIGIN": origin,
                "HTTP_X_STORE_CLIENT_IP": supplied,
                "HTTP_X_FORWARDED_FOR": "192.0.2.200",
                "wsgi.input": io.BytesIO(raw),
                "CONTENT_TYPE": "application/json",
                "CONTENT_LENGTH": str(len(raw)),
            }
            response = []
            self.app.application(
                env, lambda status, headers: response.append((status, dict(headers)))
            )
            return response[0][0].split()[0]

        self.assertEqual(request("127.0.0.1", "192.0.2.1", "https://other.test"), "403")
        self.assertEqual(request("127.0.0.1", "bad", "http://localhost"), "400")
        self.assertEqual(
            request("127.0.0.1", "192.0.2.1", "http://localhost", "DELETE"), "405"
        )
        for i in range(16):
            self.assertEqual(
                request("127.0.0.1", f"192.0.2.{i}", "http://localhost"),
                "401" if i < 15 else "429",
            )
        from auth import token_verifier

        self.assertTrue(
            self.db.execute(
                "SELECT 1 FROM throttle WHERE bucket=?",
                (token_verifier("/api/login192.0.2.1"),),
            ).fetchone()
        )
        self.assertFalse(
            self.db.execute(
                "SELECT 1 FROM throttle WHERE bucket=?",
                (token_verifier("/api/login192.0.2.200"),),
            ).fetchone()
        )

    def test_market_binding(self):
        self.assertNotEqual(
            self.import_demo(self.path, STORE_MARKET="AU").returncode, 0
        )
        self.assertEqual(self.import_demo(self.path).returncode, 0)
        self.assertEqual(len(self.ops("market")["zones"]), 3)
        with self.db:
            self.db.execute("DROP TABLE store_market")
        with patch.dict(os.environ, {}, clear=True), self.db:
            self.assertEqual(market.bind(self.db), "AU")
            self.assertEqual(market.currency(self.db), "AUD")

    def test_location_and_permissions(self):
        self.call("operations/market", status=403)
        self.call("operations/market", ZONE, 403)
        self.assertNotIn("profile", self.call("catalog"))
        self.assertEqual(self.call("catalog")["currency"], "USD")
        self.assertIn(b'"USD"', self.request("/products/" + SKU)[2])
        for change in (
            {"postcode": "2108"},
            {"postcode": "02108-0"},
            {"postcode": "00000"},
            {"country": "CA"},
            {"state": "CA"},
            {"state": "PR"},
            {"street": ""},
        ):
            self.call("checkout-quote", CART | change, 400)
        cookie = self.sign_in("new@user.test", "example-password", signup=True)
        for state, expected in [("MA", 200), ("NY", 400)]:
            self.assertEqual(
                self.request(
                    "/api/profile",
                    DEST | {"action": "address", "state": state},
                    cookie=cookie,
                )[0],
                expected,
            )
        self.assertEqual(
            json.loads(self.request("/api/profile", cookie=cookie)[2])["addresses"][0][
                "postcode"
            ],
            DEST["postcode"],
        )

    def test_zone_tax_and_requote(self):
        stale = self.call("checkout-quote", CART)
        self.assertEqual(stale["shipping"], 995)
        self.ops("market", ZONE)
        self.ops("market", ZONE, 409)
        self.ops("market", ZONE | {"fee": "-2"}, 400)
        self.ops("market", ZONE | {"method": "local", "fee": "1.50"})
        self.ops("tax", RULE)
        self.ops("tax", RULE, 409)
        self.ops("tax", RULE | {"rate": "0", "low": "02109", "high": "02109"})
        self.ops("tax", RULE | {"low": "02108", "high": "02109"}, 409)
        self.call("checkout", CART | {"expected": stale}, 409)
        self.assertEqual(
            self.call("checkout-quote", CART | {"postcode": "02109"})["tax"]["goods"], 0
        )
        self.assertEqual(
            self.call("checkout-quote", CART | {"method": "local"})["shipping"], 150
        )
        self.assertEqual(
            self.call("checkout-quote", CART | {"items": {SKU: 3}})["shipping"], 0
        )
        self.assertEqual(
            self.call("checkout-quote", CART | {"postcode": "96813", "state": "HI"})[
                "shipping"
            ],
            1995,
        )
        self.call(
            "checkout-quote",
            CART | {"method": "local", "postcode": "10001", "state": "NY"},
            409,
        )
        self.call(
            "coupons", {"code": "SAVE", "percent": 10, "active": True}, admin=True
        )
        cart = CART | {"coupon": "SAVE"}
        q = self.call("checkout-quote", cart)
        self.assertEqual(
            (
                q["currency"],
                q["shipping"],
                q["tax"]["goods"],
                q["tax"]["shipping"],
                q["total"],
            ),
            ("USD", 325, 160, 29, 2314),
        )
        self.call("checkout", cart | {"expected": q | {"total": 1}}, 409)
        result = self.call("checkout", cart | {"expected": q, "address": "ignore this"})
        self.call("checkout", cart | {"expected": q}, 409)
        self.ops(
            "market",
            DEST
            | {
                "action": "business",
                "company": "Changed LLC",
                "email": "owner@store.test",
                "timezone": "America/Chicago",
            },
        )
        self.call("demo-pay", {"token": result["tracking"]})
        row = self.db.execute("SELECT * FROM orders").fetchone()
        self.assertEqual(row["address"], "1 Example Way, Boston, MA")
        self.call("fulfillment", {"action": "refund", "id": row["id"]}, admin=True)
        docs = self.db.execute("SELECT * FROM documents ORDER BY id").fetchall()
        self.assertEqual([(d["amount"], d["tax"]) for d in docs], [(2314, 189)] * 2)
        for doc in docs:
            snap = json.loads(doc["snapshot"])
            self.assertEqual(snap["currency"], "USD")
            self.assertIn("Demo Store LLC", snap["seller"])
            self.assertTrue(tax.render(doc).startswith(b"%PDF"))
        self.assertIn(
            "USD",
            self.db.execute("SELECT payload FROM outbox WHERE kind='order'").fetchone()[
                0
            ],
        )
        self.assertIn(b"USD cents", finance.export(self.ops("finance")))
        self.assertEqual(self.ops("finance")["timezone"], "America/Chicago")

    def test_report_dst(self):
        with self.db as db:
            for t in (
                "2026-03-08 04:59:59",
                "2026-03-08 05:00:00",
                "2026-03-09 03:59:59",
                "2026-03-09 04:00:00",
            ):
                db.execute(
                    "INSERT INTO documents(kind,amount,tax,created) VALUES('CN',1,0,?)",
                    (t,),
                )
        report = self.ops("finance?period=custom&start=2026-03-08&end=2026-03-08")
        self.assertEqual(report["totals"]["Refunds"], 2)

    def test_production_setup(self):
        from checks.publishing_demo import settings

        live = settings(self.directory) | {"INVOICE_ISSUER": ""}
        dbfile = self.directory / "live-test.sqlite3"
        result = self.import_demo(dbfile, **live)
        self.assertEqual(result.returncode, 0, result.stderr)
        with (
            patch.object(self.app, "DB_PATH", dbfile),
            closing(self.app.connect()) as db,
        ):
            self.assertNotIn("company", market.profile(db))
            self.assertEqual(market.zones(db), [])
            self.assertFalse(tax.dashboard(db, None, False, {})["rules"])

    def test_us_provider(self):
        self.ops("market", self.review())
        with (
            patch.object(self.app, "DEMO", False),
            patch.object(self.app, "STRIPE_KEY", "sk_test_fixture"),
            patch.dict(os.environ, APPROVED_SKUS="TEST-CUBE"),
            patch.object(
                self.app,
                "stripe",
                return_value={"url": "https://example.test", "id": "cs_example"},
            ) as provider,
        ):
            self.call("checkout-quote", CART, 409)
            self.ops("tax", RULE | {"rate": "0"})
            quote = self.call("checkout-quote", CART)
            self.call("checkout", CART | {"expected": quote})
            params = provider.call_args.args[1]
            self.assertEqual(params["line_items[0][price_data][currency]"], "usd")
            self.assertEqual(params["line_items[1][price_data][currency]"], "usd")
            self.assertEqual(params["billing_address_collection"], "required")
            self.assertEqual(params["payment_method_options[card][request_three_d_secure]"], "any")
            order = self.db.execute("SELECT * FROM orders").fetchone()

            def webhook(currency):
                event = {
                    "type": "checkout.session.completed",
                    "id": "evt_checkout",
                    "livemode": False,
                    "data": {
                        "object": {
                            "id": "cs_example",
                            "metadata": {"order_id": order["id"]},
                            "currency": currency,
                            "amount_total": 2995,
                            "payment_status": "paid",
                            "payment_intent": "pi_test",
                        }
                    },
                }
                stamp = str(int(time.time()))
                sig = hmac.digest(
                    self.app.WEBHOOK_SECRET.encode(),
                    (stamp + "." + json.dumps(event)).encode(),
                    "sha256",
                ).hex()
                return self.request(
                    "/api/stripe/webhook",
                    event,
                    headers={"Stripe-Signature": "t=" + stamp + ",v1=" + sig},
                )[0]

            self.assertEqual(webhook("aud"), 409)
            self.assertEqual(webhook("usd"), 200)
            self.assertEqual(webhook("usd"), 200)
            self.assertEqual(len(self.ops("tax")["documents"]), 1)
            intent = {
                "id": "pi_test",
                "status": "succeeded",
                "amount_received": 2995,
                "latest_charge": {"amount_refunded": 0},
            }
            for currency in ("aud", "usd"):
                provider.return_value = intent | {"currency": currency}
                if currency == "aud":
                    with self.assertRaises(Invalid):
                        payments.change(
                            self.db, None, False, {"id": order["id"]}, provider
                        )
                else:
                    payments.change(self.db, None, False, {"id": order["id"]}, provider)
                    self.assertEqual(
                        self.db.execute("SELECT status FROM reconciliation").fetchone()[
                            0
                        ],
                        "matched",
                    )

            self.db.commit()
            provider.return_value = {
                "id": "re_test",
                "status": "succeeded",
                "amount": 2995,
                "currency": "usd",
                "payment_intent": "pi_test",
            }
            self.call(
                "fulfillment", {"action": "refund", "id": order["id"]}, admin=True
            )
            self.assertEqual(self.ops("tax")["documents"][0]["kind"], "CN")

    def test_payment_minimum_and_cart_limit(self):
        self.enterContext(patch.object(self.app, "DEMO", False))
        self.ops("tax", RULE | {"rate": "0"})
        self.ops("market", ZONE | {"fee": "0", "threshold": "0"})
        self.enterContext(patch.dict(os.environ, APPROVED_SKUS="OTHER"))
        self.call("checkout-quote", CART, 403)
        variants = [f"test-{i}" for i in range(100)]
        with self.db as db:
            db.execute("UPDATE variants SET price=5 WHERE id=?", (SKU,))
            db.executemany("INSERT INTO variants VALUES(?,?,'Cloud',?,100,1,1)",
                           [(v, SKU, v) for v in variants])
            for variant in [SKU, *variants]:
                eligibility.save(db, {"email":"admin@demo.test"}, self.review(variant))
        self.enterContext(patch.dict(os.environ, APPROVED_SKUS="TEST-CUBE," + ",".join(variants)))
        self.call("checkout-quote", CART, 409)
        for n in (99, 100):
            cart = CART | {"items": dict.fromkeys(variants[:n], 1)}
            with self.db as db:
                db.execute("UPDATE shipping_zones SET threshold=NULL,fee=500 WHERE method='parcel'")
            quote = self.call("checkout-quote", cart)
            self.assertEqual(quote["shipping"], 500)
            with patch.object(self.app, "stripe", return_value={"id": f"cs_{n}", "url": "https://example.test"}) as provider:
                self.call("checkout", cart | {"expected": quote})
                params = provider.call_args.args[1]
                values = [v for k, v in params.items() if k.endswith("[unit_amount]")]
                self.assertEqual(len(values), 100 if n == 99 else 1)
                self.assertEqual(sum(values), quote["total"])
            with self.db as db:
                db.execute("UPDATE variants SET stock=1")

    def test_real_catalog_ids_and_permits(self):
        import base64
        from dataclasses import asdict

        from mcf.config import permits

        with patch.object(self.app, "DEMO", False), self.db as db:
            saved = self.app.manage_catalog(db, {
                "action": "save", "name": "Cloud puzzle", "category": "Puzzles",
                "description": "Paper", "feature": "Clouds", "series": "Sky", "price": "5",
                "photo": base64.b64encode((self.app.PUBLIC / "hero.webp").read_bytes()).decode(),
            })
            parent = saved["id"]
            self.assertTrue(parent.startswith("item-"))
            self.app.manage_variant(db, {"product_id": parent, "label": "Blue", "price": 500,
                                        "active": True, "sku": "CLOUD-BLUE"})
            variants = [r[0] for r in db.execute("SELECT id FROM variants WHERE product_id=?", (parent,))]
            self.assertEqual(len(variants), 2)
            entries = [asdict(Permit(v, "Puzzles", digest(candidate(db, v)), f"SKU-{i}",
                                     f"B00000000{i}", "Cloud puzzle")) for i, v in enumerate(variants)]
            path = self.directory / "synthetic-permits.json"
            path.write_text(json.dumps(entries))
            self.assertEqual(set(permits(path)), set(variants))
            entries[0]["variant"] = "item-unknown"
            path.write_text(json.dumps(entries))
            with self.assertRaises(ValueError):
                permits(path)

    def test_us_mcf(self):
        with patch.dict(os.environ, {"MCF_MODE": "mock"}, clear=True):
            cfg = Config.load(True, "US")
            self.assertEqual((cfg.market, cfg.region), ("ATVPDKIKX0DER", "na"))
            os.environ["MCF_MARKETPLACE_ID"] = "A39IBJ37TRP1C6"
            with self.assertRaises(ValueError):
                Config.load(True, "US")
        permit = Permit(
            SKU,
            "Puzzles",
            digest(candidate(self.db, SKU)),
            "SELLER-1",
            "B000000001",
            "Test puzzle",
        )
        svc = Service(replace(cfg, approvals={SKU: permit}), self.app.connect)
        self.enterContext(patch.object(self.app, "MCF", svc))
        self.call("mcf", {"action": "enable", "id": SKU}, admin=True)
        self.assertTrue(svc.tick())
        cart = CART | {"method": "mcf"}
        native = svc.api.preview

        def wrong(body):
            response = native(body)
            response["plannedShipments"][0]["offers"][0]["estimatedPrice"][
                "totalPrice"
            ]["currencyCode"] = "AUD"
            return response

        with patch.object(svc.api, "preview", side_effect=wrong):
            self.call("checkout-quote", cart, 409)
        with patch.object(svc.api, "preview", wraps=native) as preview:
            q = self.call("checkout-quote", cart)
            self.assertEqual(q["shipping"], 750)
            body = preview.call_args.args[0]
            self.assertEqual(body["origin"]["countryCode"], "US")
            self.assertEqual(
                body["destination"]["deliveryAddress"]["postalCode"], DEST["postcode"]
            )
        result = self.call("checkout", cart | {"expected": q})
        self.call("demo-pay", {"token": result["tracking"]})
        with patch.object(svc.api, "create", wraps=svc.api.create) as create:
            self.assertTrue(svc.tick())
            self.assertEqual(
                create.call_args.args[0]["destination"]["deliveryAddress"][
                    "countryCode"
                ],
                "US",
            )
