"""Independent HTTP exercises of store operations, using synthetic goods only."""

import json
import os
from contextlib import closing
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from checks.security_checks import StorefrontFixture
from store import eligibility, mail

EMAIL = "sam@customer.test"
PASSWORD = "sample password 123!"


class DeliveryEligibilityChecks(TestCase):
    def test_flagged_routes_and_exact_owner_switch(self):
        flags = ("restricted", "hazmat", "adult")
        methods = (None, "parcel", "local", "mcf", "unknown")
        routes = ("special", "store", "either", "hold", "amazon", "unreviewed")
        for switch, demo in product((None, "0", "true", "01", "1"), (False, True)):
            with patch.dict(os.environ, SHIPPO_TOKEN="shippo_test_fixture"):
                if switch is None:
                    os.environ.pop("SPECIAL_SALES_AUTHORIZED", None)
                else:
                    os.environ["SPECIAL_SALES_AUTHORIZED"] = switch
                self.assertFalse(eligibility.permitted(None, demo))
                allowed: set[str] = set()
                if demo or switch == "1":
                    allowed.update(("special", "store", "either"))
                if demo:
                    allowed.add("unreviewed")
                for flag, route in product(flags, routes):
                    rule = {"route": route, flag: True}
                    with self.subTest(switch=switch, demo=demo, rule=rule):
                        self.assertEqual(
                            [
                                m
                                for m in methods
                                if eligibility.permitted(rule, demo, m)
                            ],
                            [None, "parcel"] if route in allowed else [],
                        )

    def test_unflagged_routes_ignore_owner_switch(self):
        methods = (None, "parcel", "local", "mcf")
        for switch, demo in product(("0", "1"), (False, True)):
            with patch.dict(os.environ, SPECIAL_SALES_AUTHORIZED=switch):
                for route, allowed in {
                    "special": (),
                    "hold": (),
                    "unreviewed": methods if demo else (),
                    "store": (None, "parcel", "local"),
                    "amazon": (None, "mcf"),
                    "either": methods,
                }.items():
                    rule = {"route": route}
                    with self.subTest(switch=switch, demo=demo, route=route):
                        self.assertEqual(
                            tuple(
                                m
                                for m in methods
                                if eligibility.permitted(rule, demo, m)
                            ),
                            allowed,
                        )


class StoreChecks(StorefrontFixture):
    @classmethod
    def setUpClass(cls):
        # Tests advance the queue explicitly, including provider failure scenarios.
        cls.enterClassContext(patch.object(mail, "run", return_value=None))
        super().setUpClass()

    def setUp(self):
        self.path = self.directory / (self._testMethodName + ".sqlite3")
        result = self.import_demo(self.path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.enterContext(patch.object(self.app, "DB_PATH", self.path))
        self.admin = self.sign_in()
        self.db = self.enterContext(closing(self.app.connect()))
        self.db.execute(
            "INSERT INTO products(id,name,category,series,price,image,description,feature) VALUES('cube','Puzzle','Toys','Puzzles',1000,'','Sample','Puzzle')"
        )
        self.db.execute(
            "INSERT INTO variants VALUES('cube','cube','Standard','TEST-CUBE',1000,9,1)"
        )
        self.db.commit()

    def call(self, path, data=None, cookie=None, status=200):
        code, headers, raw = self.request("/api/" + path, data, cookie=cookie)
        self.assertEqual(code, status, raw[:200])
        self.assertEqual(headers.get("cache-control"), "no-store")
        return json.loads(raw)

    def ops(self, name, data=None, status=200):
        return self.call("operations/" + name, data, self.admin, status)

    def order(self, customer=None, **kwargs):
        data = {
            "items": {"cube": 2},
            "email": EMAIL,
            "name": "Sam",
            "method": "parcel",
            "address": "Example",
            "postcode": "2000",
        } | kwargs
        result = self.call("checkout", data, customer)
        return self.db.execute(
            "SELECT * FROM orders WHERE tracking=?", (result["tracking"],)
        ).fetchone()

    def test_mixed_gallery_access_ranges_order_and_copy(self):
        from checks.video_fixture import encoded
        from store import supply

        with self.db:
            self.db.execute("UPDATE products SET image='/sample.webp' WHERE id='cube'")
        clip = {
            "action": "add",
            "label": "View in motion",
            "video": True,
            "photo": encoded(),
        }

        def gallery(data, status=200):
            return self.call(
                "manage-gallery", {"id": "cube", **data}, self.admin, status
            )

        self.call("manage-gallery", {"id": "cube", **clip}, status=403)
        gallery({**clip, "photo": "bad!"}, 400)
        media = gallery(clip)["media"]
        self.assertEqual(len(media), 2)
        movie = media[1]
        path = movie["video"]
        self.ops(
            "studio",
            {
                "action": "style",
                "variant": "cube",
                "was": 0,
                "photo": movie["id"],
                "threshold": 0,
            },
            400,
        )
        self.assertFalse(
            any(row["id"] == movie["id"] for row in self.ops("studio")["gallery"])
        )
        self.assertEqual(self.request(movie["url"])[1]["content-type"], "image/webp")
        status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "video/mp4")
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertNotIn(b"Private test metadata", body)
        status, headers, part = self.request(path, headers={"Range": "bytes=6-22"})
        self.assertEqual((status, part), (206, body[6:23]))
        self.assertEqual(headers["content-range"], f"bytes 6-22/{len(body)}")
        self.assertEqual(
            self.request(path, headers={"Range": "bytes=9999999-"})[0], 416
        )
        order = ["main", movie["id"]]
        change = {"previous": order, "action": "arrange"}
        for invalid in (
            order[::-1],
            ["main", "main"],
            ["main", "unknown"],
            [[], "main"],
        ):
            gallery({**change, "order": invalid}, 400)
        for _ in range(3):
            gallery(clip)
        gallery(clip, 400)
        gallery({**change, "order": order}, 409)
        with self.db:
            duplicate = supply.duplicate(self.db, "cube", True)
        products = self.call("manage-catalog", cookie=self.admin)["products"]
        copied = next(p for p in products if p["id"] == duplicate)["gallery"][0]
        self.assertNotEqual(copied["video"], path)
        self.assertEqual(self.request(copied["video"])[0], 404)
        self.assertEqual(self.request(copied["video"], cookie=self.admin)[2], body)
        self.call("manage-catalog", {"action": "archive", "id": "cube"}, self.admin)
        for url in (path, movie["url"]):
            self.assertEqual(self.request(url)[0], 404)
            self.assertEqual(self.request(url, cookie=self.admin)[0], 200)
        remove = {"action": "remove", "photo_id": movie["id"]}
        gallery({**remove, "id": duplicate}, 404)
        gallery(remove)
        for url in (path, movie["url"]):
            self.assertEqual(self.request(url, cookie=self.admin)[0], 404)
        self.assertEqual(self.request(copied["video"], cookie=self.admin)[2], body)

    def test_email(self):
        self.call("operations/mail", status=403)
        self.ops("mail", {"kind": "order", "subject": "Hello {bad}", "body": "No"}, 400)
        self.ops(
            "mail",
            {
                "action": "template",
                "kind": "order",
                "subject": "New {order}",
                "body": "Due {amount}",
            },
        )
        order = self.order()
        self.call("demo-pay", {"token": order["tracking"]})
        inbox: list = []
        self.assertTrue(mail.process(self.app.connect, True, "", inbox.append))
        self.assertIn(order["id"], inbox[0]["Subject"])

        def fail(msg):
            raise OSError()

        for _ in range(5):
            self.db.execute("UPDATE outbox SET due=0")
            self.db.commit()
            mail.process(self.app.connect, True, "", fail)
        view = self.ops("mail")
        self.assertNotIn(EMAIL, str(view))
        receipt = view["messages"][0]
        self.assertEqual((receipt["kind"], receipt["status"]), ("receipt", "failed"))
        self.ops("mail", {"action": "retry", "id": receipt["id"]})
        self.assertEqual(self.ops("mail")["messages"][0]["status"], "queued")

    def link(self, email=EMAIL):
        from store.accounts import signed

        key = self.db.execute(
            "SELECT id FROM challenges WHERE email=?", (email,)
        ).fetchone()[0]
        return signed(self.db, True, key)

    def test_account(self):
        self.call("access", {"action": "verify", "email": EMAIL})
        link = self.link()
        self.call("login", {"email": EMAIL, "password": PASSWORD}, status=401)
        self.call("password", {"link": link, "password": PASSWORD})
        self.call("password", {"link": link, "password": PASSWORD}, status=403)
        cookie = self.sign_in(EMAIL, PASSWORD)
        self.call("profile", {"action": "name", "name": "Sam"}, cookie)
        self.call(
            "profile",
            {
                "action": "address",
                "street": "Example",
                "suburb": "Town",
                "state": "NSW",
                "postcode": "2000",
            },
            cookie,
        )
        self.assertEqual(
            self.call("profile", cookie=cookie)["addresses"][0]["street"], "Example"
        )
        self.order(cookie)
        self.assertEqual(len(self.call("orders", cookie=cookie)["orders"]), 1)
        self.call("access", {"action": "reset", "email": EMAIL})
        self.call("password", {"link": self.link(), "password": PASSWORD + "x"})
        self.call("profile", cookie=cookie, status=403)
        cookie = self.sign_in(EMAIL, PASSWORD + "x")
        self.call("profile", {"action": "delete", "password": PASSWORD + "x"}, cookie)
        self.assertIsNone(self.call("me", cookie=cookie)["user"])
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM addresses").fetchone()[0], 0
        )
        for _ in range(6):
            self.call("access", {"email": "other@example.test", "action": "reset"})
        self.call(
            "access", {"email": "other@example.test", "action": "reset"}, status=429
        )

    def test_primary_administrator_retains_access(self):
        staff = self.ops("team")["staff"]
        owner = next(p for p in staff if p["primary"])
        invite = {
            "action": "invite",
            "email": EMAIL,
            "role": "admin",
            "department": "Sales",
            "responsibility": "Manage catalog",
        }
        self.ops("team", invite)
        self.call("password", {"link": self.link(), "password": PASSWORD})
        other = self.sign_in(EMAIL, PASSWORD)
        for change in (
            {"action": "disable"},
            invite | {"action": "edit", "role": "driver"},
        ):
            self.call("operations/team", change | {"id": owner["id"]}, other, 409)
        self.assertEqual(self.ops("team")["self"], owner["id"])

    def test_team(self):
        data = {
            "email": EMAIL,
            "role": "driver",
            "department": "Local",
            "responsibility": "Delivery",
            "action": "invite",
        }
        self.ops("team", data)
        self.call("password", {"link": self.link(), "password": PASSWORD})
        driver = self.sign_in(EMAIL, PASSWORD)
        self.call("operations/team", cookie=driver, status=403)
        self.call("operations/team", data, driver, 403)
        uid = self.call("me", cookie=driver)["user"]["id"]
        self.ops("team", data | {"action": "edit", "id": uid})
        self.ops(
            "team", {"action": "assign", "description": "Review roster", "id": uid}
        )
        task = self.call("tasks", cookie=driver)["tasks"][0]
        self.call("tasks", {"id": task["id"]}, self.admin, 404)
        self.call("tasks", {"id": task["id"]}, driver)
        self.assertEqual(sum(r["completed"] for r in self.ops("team")["staff"]), 1)
        self.ops("team", {"action": "disable", "id": uid})
        self.call("tasks", cookie=driver, status=403)
        self.call("login", {"email": EMAIL, "password": PASSWORD}, status=401)
        self.ops("team", {"action": "enable", "id": uid})
        self.sign_in(EMAIL, PASSWORD)

    def paid(self, **kwargs):
        order = self.order(**kwargs)
        self.call("demo-pay", {"token": order["tracking"]})
        return order

    def test_guest_receipt_only_claimable_once_by_matching_customer(self):
        order = self.paid()
        oid = order["id"]
        row = self.db.execute("SELECT * FROM outbox WHERE kind='receipt'").fetchone()
        content = mail.compose(self.db, row, True, "http://localhost").get_content()
        self.assertIn("/tracking?token=" + order["tracking"], content)
        code = content.strip().splitlines()[-1]
        self.assertNotIn(code, row["payload"])
        claim = {"action": "claim", "order": oid, "code": code}
        other = self.sign_in("other@customer.test", PASSWORD, signup=True)
        owner = self.sign_in(EMAIL, PASSWORD, signup=True)
        self.call("profile", claim, other, 409)
        self.call("profile", claim | {"code": order["tracking"]}, owner, 409)
        self.call("profile", claim, owner)
        self.call("profile", claim, owner, 409)
        self.assertEqual(self.call("orders", cookie=other)["orders"], [])
        document = self.call("orders", cookie=owner)["orders"][0]["documents"][0]
        url = "/api/invoices/" + str(document["id"]) + ".pdf"
        self.assertEqual(self.request(url, cookie=owner)[0], 200)
        self.assertEqual(self.request(url, cookie=other)[0], 404)
        self.assertNotIn("documents", self.call("track?token=" + order["tracking"]))

    def test_parcels(self):
        order = self.paid()
        data = {
            "id": order["id"],
            "carrier": "Sample",
            "tracking": "123",
            "note": "Customer updated",
        }
        self.ops("parcels", data | {"action": "deliver"}, 409)
        for action in ("dispatch", "exception", "correct", "resume", "deliver"):
            self.ops("parcels", data | {"action": action, "tracking": action})
        self.assertEqual(len(self.ops("parcels")["events"]), 5)
        self.assertEqual(
            self.call("track?token=" + order["tracking"])["state"], "delivered"
        )
        self.assertNotIn("carrier", self.call("track?token=" + order["tracking"]))
        self.ops("parcels", data | {"action": "cancel", "id": self.paid()["id"]})
        self.ops(
            "parcels",
            data | {"action": "dispatch", "id": self.paid(method="local")["id"]},
            409,
        )

    def test_tax(self):
        rule = {
            "name": "Synthetic area",
            "low": 2000,
            "high": 2001,
            "bps": 1000,
            "mode": "exclusive",
            "delivery": 1,
        }
        self.ops("tax", rule)
        self.ops("tax", rule, 409)
        owner = self.sign_in(EMAIL, PASSWORD, signup=True)
        order = self.paid(customer=owner)
        self.assertEqual(order["total"], 3295)
        doc = self.call("orders", cookie=owner)["orders"][0]["documents"][0]
        path = "/api/invoices/" + str(doc["id"]) + ".pdf"
        self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(
            self.request(
                path, cookie=self.sign_in("unrelated@other.test", PASSWORD, signup=True)
            )[0],
            404,
        )
        for cookie in (self.admin, owner):
            status, headers, pdf = self.request(path, cookie=cookie)
            self.assertEqual(
                (status, headers["content-type"]), (200, "application/pdf")
            )
            self.assertTrue(pdf.startswith(b"%PDF"))
        self.call("fulfillment", {"action": "refund", "id": order["id"]}, self.admin)
        self.assertEqual(self.ops("tax")["totals"][0]["tax"], 0)
        self.assertEqual(self.ops("tax")["documents"][0]["kind"], "CN")
        self.ops("tax", {"action": "remove", "id": 1})
        self.ops("tax", rule | {"mode": "inclusive"})
        self.assertEqual(self.paid()["total"], 2995)
        self.assertEqual(self.ops("tax")["documents"][0]["tax"], 272)

    def test_archived_stock_cannot_ship_or_change_sku(self):
        oid = self.paid()["id"]
        with self.db as db:
            with self.assertRaises(self.app.Failure):
                self.app.manage_variant(db, {"id": "cube", "product_id": "cube", "sku": "NEW-SKU",
                                             "price": 500, "label": "Square", "active": True})
            self.app.manage_catalog(db, {"action": "archive", "id": "cube"})
        self.assertTrue(self.call("orders", cookie=self.admin)["orders"][0]["stopSale"])
        self.ops("parcels", {"id": oid, "action": "dispatch", "carrier": "Test", "tracking": "123"}, 403)
        self.call("fulfillment", {"id": oid, "action": "ship", "detail": "Test"}, self.admin, 403)
        self.call("fulfillment", {"id": oid, "action": "refund"}, self.admin)

    def test_payments(self):
        self.call(
            "coupons", {"code": "SAMPLE", "percent": 10, "active": True}, self.admin
        )
        order = self.paid(coupon="sample")
        oid = order["id"]
        self.assertEqual(order["total"], 2795)
        self.call("demo-pay", {"token": order["tracking"]})
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0],
            7,
        )
        self.ops(
            "parcels",
            {"action": "dispatch", "id": oid, "carrier": "Local", "tracking": "123"},
        )
        self.ops("parcels", {"action": "deliver", "id": oid})
        self.call("return", {"token": order["tracking"], "reason": "Test"})
        refund = {
            "action": "partial_refund",
            "id": oid,
            "line": 0,
            "quantity": 1,
            "restock": True,
        }
        self.call("fulfillment", refund, self.admin)
        self.call("fulfillment", refund | {"quantity": 2}, self.admin, 409)
        self.ops("payments", {"action": "check", "id": oid})
        self.assertEqual(self.ops("payments")["orders"][0]["refunded"], 900)
        self.call("fulfillment", {"action": "refund", "id": oid}, self.admin)
        self.call("fulfillment", {"action": "restock", "id": oid}, self.admin)
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0],
            9,
        )
        self.assertEqual(self.ops("tax")["totals"][0]["gross"], 0)

    def test_damaged_return_and_cancel_after_approval_withdrawn(self):
        from store import parcels

        self.ops("finance", {"variant": "cube", "cents": 400})
        order = self.paid()
        oid = order["id"]
        self.ops("parcels", {"action": "dispatch", "id": oid, "carrier": "Local", "tracking": "123"})
        self.ops("parcels", {"action": "deliver", "id": oid})
        self.call("return", {"token": order["tracking"], "reason": "One damaged"})
        self.call("fulfillment", {"id": oid, "action": "partial_refund", "line": 0,
                  "quantity": 1, "restock": False}, self.admin)
        for action in ("refund", "restock"):
            self.call("fulfillment", {"id": oid, "action": action}, self.admin)
        self.assertEqual(self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0], 8)
        self.assertEqual(self.ops("finance")["totals"]["Estimated goods cost"], 400)
        second = self.paid()["id"]
        with patch.object(parcels, "approved", return_value=False):
            self.ops("parcels", {"action": "dispatch", "id": second}, 403)
            self.ops("parcels", {"action": "cancel", "id": second, "note": "Withdrawn"})
            self.call("fulfillment", {"action": "refund", "id": second}, self.admin)
        self.assertEqual(self.app.get_order(self.db, second)["payment"], "refunded")

    def test_retry_lost_session_and_reconcile_expiry(self):
        import os

        self.enterContext(patch.object(self.app, "DEMO", False))
        self.enterContext(patch.object(self.app, "STRIPE_KEY", "sk_test_fixture"))
        self.enterContext(patch.dict(os.environ, APPROVED_SKUS="TEST-CUBE"))
        data = {"items": {"cube": 2}, "name": "Sam", "email": EMAIL, "postcode": "2000",
                "method": "parcel", "address": "Test street"}
        quote = self.call("checkout-quote", data)
        with patch.object(self.app, "stripe") as provider:
            provider.side_effect = self.app.Failure("Lost response", 502)
            self.call("checkout", data | {"expected": quote}, status=502)
            next_quote = self.call("checkout-quote", data)
            self.call("checkout", data | {"expected": next_quote}, status=409)
            self.call("checkout", data | {"expected": quote, "email": "other@demo.test"}, status=409)
            self.assertEqual(provider.call_count, 1)
            provider.side_effect = None
            provider.return_value = {"id": "cs_recovered", "url": "https://example.test"}
            self.call("checkout", data | {"expected": quote})
            self.assertEqual(provider.call_args_list[0], provider.call_args_list[1])
            self.assertEqual(self.db.execute("SELECT count(*) FROM orders").fetchone()[0], 1)
            self.assertEqual(self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0], 7)
            oid = self.db.execute("SELECT id FROM orders").fetchone()[0]
            check = {"id": oid, "action": "session", "session": "cs_recovered"}
            self.call("operations/payments", check, status=403)
            provider.return_value = {"id": "cs_recovered", "currency": "aud", "amount_total": 2995,
                                     "livemode": False, "status": "expired", "payment_status": "unpaid",
                                     "metadata": {"order_id": "wrong"}}
            self.ops("payments", check, 409)
            provider.return_value["metadata"]["order_id"] = oid
            self.ops("payments", check)
            self.ops("payments", check, 409)
            self.assertEqual(self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0], 9)

    def test_provider(self):
        import hmac
        import os
        import time

        data = {
            "items": {"cube": 1},
            "name": "Sam",
            "email": EMAIL,
            "postcode": "2000",
            "method": "parcel",
            "address": "Example",
        }
        self.enterContext(patch.object(self.app, "DEMO", False))
        self.enterContext(patch.object(self.app, "STRIPE_KEY", "sk_test_fixture"))
        self.enterContext(patch.dict(os.environ, APPROVED_SKUS="TEST-CUBE"))
        provider = self.enterContext(
            patch.object(
                self.app,
                "stripe",
                return_value={"url": "https://example.test", "id": "cs_example"},
            )
        )
        data["expected"] = self.call("checkout-quote", data)
        self.call("checkout", data)
        self.call("checkout", data, status=409)
        self.assertEqual(provider.call_count, 1)
        oid = self.db.execute("SELECT id FROM orders").fetchone()[0]
        obj = {
            "id": "cs_example",
            "amount_total": 1995,
            "metadata": {"order_id": oid},
            "payment_status": "paid",
            "payment_intent": "pi_example",
            "currency": "aud",
        }

        def hook(kind, num, obj):
            event = {
                "type": kind,
                "id": num,
                "livemode": False,
                "data": {"object": obj},
            }
            stamp = str(int(time.time()))
            signature = hmac.digest(
                self.app.WEBHOOK_SECRET.encode(),
                (stamp + "." + json.dumps(event)).encode(),
                "sha256",
            ).hex()
            return self.request(
                "/api/stripe/webhook",
                event,
                headers={"Stripe-Signature": "t=" + stamp + ",v1=" + signature},
            )[0]

        self.call("stripe/webhook", {}, status=400)
        review = {"id": "prv_test", "payment_intent": "pi_example"}
        self.assertEqual(hook("review.opened", "risk1", review), 200)
        for _ in range(2):
            self.assertEqual(hook("checkout.session.completed", "evt1", obj), 200)
        self.assertTrue(self.ops("payments")["orders"][0]["held"])
        self.ops("parcels", {"id": oid, "action": "dispatch", "carrier": "Test", "tracking": "A"}, 409)
        self.call("fulfillment", {"action": "prepare", "id": oid}, self.admin, 409)
        self.assertEqual(hook("review.closed", "risk2", review | {"closed_reason": "approved"}), 200)
        self.assertEqual(hook("review.opened", "risk3", review), 200)
        self.assertFalse(self.ops("payments")["orders"][0]["held"])
        self.assertEqual(len(self.ops("tax")["documents"]), 1)
        provider.return_value = {
            "id": "re_ex",
            "status": "pending",
            "amount": 1995,
            "currency": "aud",
            "payment_intent": "pi_example",
        }
        self.call("fulfillment", {"action": "refund", "id": oid}, self.admin)
        self.assertEqual(self.ops("payments")["orders"][0]["payment"], "refund pending")
        for n in ("evt2", "evt3"):
            self.assertEqual(
                hook(
                    "refund.updated", n, provider.return_value | {"status": "succeeded"}
                ),
                200,
            )
        self.assertEqual(len(self.ops("tax")["documents"]), 2)
        for n in ("late1", "late2"):
            self.assertEqual(hook("refund.failed", n, provider.return_value | {"status": "failed"}), 200)
        self.assertEqual(len(self.ops("tax")["documents"]), 2)
        self.assertEqual(self.ops("payments")["refunds"][0]["status"], "reversed")
        self.assertEqual(len(self.ops("payments")["exceptions"]), 1)
        self.assertEqual(self.call("orders", cookie=self.admin)["orders"][0]["payment"], "refund requires attention")
        self.call("fulfillment", {"action": "refund", "id": oid}, self.admin, 409)
        resolution = {"id": oid, "action": "resolve", "reference": "re_ex", "resolution": "Test remedy R1"}
        self.ops("payments", resolution)
        self.ops("payments", resolution, 409)
        self.assertFalse(self.ops("payments")["exceptions"])

    def test_finance(self):
        self.ops("finance", {"variant": "cube", "cents": 250})
        order = self.paid()
        self.ops("finance", {"variant": "cube", "cents": 600})
        for period in [
            "daily",
            "weekly",
            "monthly",
            "custom&start=2000-01-01&end=2099-01-01",
        ]:
            report = self.ops("finance?period=" + period)
            self.assertEqual(report["totals"]["Estimated gross profit"], 2495)
            self.assertEqual(report["sales"][0]["qty"], 2)
        self.call("fulfillment", {"action": "refund", "id": order["id"]}, self.admin)
        self.call("fulfillment", {"action": "restock", "id": order["id"]}, self.admin)
        self.assertEqual(self.ops("finance")["totals"]["Estimated gross profit"], 0)
        self.assertEqual(self.request("/api/finance.csv")[0], 403)
        self.assertIn(
            b"Gross goods", self.request("/api/finance.csv", cookie=self.admin)[2]
        )

    def test_marketing(self):
        import xml.etree.ElementTree as xml

        from store import marketing
        from store.accounts import signed

        self.ops(
            "marketing",
            {
                "action": "seo",
                "path": "/products/cube",
                "title": "Paper puzzles",
                "description": "Gift guide",
            },
        )
        self.ops(
            "marketing",
            {"action": "seo", "path": "/", "title": "<script>", "description": "Bad"},
            400,
        )
        page = self.request("/products/cube")[2]
        for marker in (
            b"application/ld+json",
            b"og:title",
            b"<title>Paper puzzles",
            b"canonical",
        ):
            self.assertIn(marker, page)
        site = self.request("/sitemap.xml")[2]
        self.assertIn(b"/products/cube", site)
        xml.fromstring(site)
        self.assertIn(b"Sitemap", self.request("/robots.txt")[2])
        self.call("subscribe", {"email": EMAIL})
        campaign = {
            "action": "campaign",
            "subject": "Gift ideas",
            "body": "Example campaign",
        }
        self.ops("marketing", campaign, 409)

        def key():
            return self.db.execute("SELECT key FROM consent").fetchone()[0]

        link = signed(self.db, True, key())
        self.call("newsletter", {"action": "confirm", "link": link})
        self.call("newsletter", {"action": "confirm", "link": link}, status=404)
        self.ops("marketing", campaign)
        row = self.db.execute("SELECT * FROM outbox WHERE kind='campaign'").fetchone()
        values = json.loads(row["payload"])
        import os

        from store.common import Invalid

        with (patch.dict(os.environ, {"MARKETING_SENDER": "", "MARKETING_POSTAL_ADDRESS": ""}),
              self.assertRaises(Invalid)):
            marketing.change(self.db, None, False, campaign)
        with patch.dict(os.environ, {"MARKETING_SENDER": "Test Shop", "MARKETING_POSTAL_ADDRESS": "Example PO Box",
                                     "ACCOUNT_SECRET": "test" * 10}):
            self.assertIn("Example PO Box", marketing.content(self.db, row, False, "", values)[1])
        self.assertIn(
            "#unsubscribe", marketing.content(self.db, row, True, "", values)[1]
        )
        self.call(
            "newsletter",
            {"action": "unsubscribe", "link": signed(self.db, True, key())},
        )
        self.assertIsNone(marketing.content(self.db, row, True, "", values))
        self.assertEqual(self.ops("marketing")["subscribers"], [])

    def test_maintenance(self):
        import sqlite3

        from store import ops

        self.assertEqual(self.request("/healthz")[0], 200)
        self.assertEqual(self.request("/readyz")[0], 200)
        self.call("metrics", status=403)
        self.assertIn("mail", self.call("metrics", cookie=self.admin))
        self.assertEqual(
            self.request(
                "/api/operations/mail",
                {},
                cookie=self.admin,
                headers={"Origin": "https://unrelated.test"},
            )[0],
            403,
        )
        self.paid()
        backup = ops.backup(self.path, self.directory, "demo")
        with self.assertRaises(ValueError):
            ops.copy_database(backup, self.directory / "wrong.sqlite3", "live", True)
        with closing(sqlite3.connect(backup)) as db, db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM documents").fetchone()[0], 1
            )
            db.execute("UPDATE instance_mode SET mode='live'")
            db.execute("INSERT INTO mcf_jobs(scope,kind,target,due) VALUES ('test','order','demo',1)")
            db.execute("INSERT INTO cms_recovery VALUES ('test',1,'{}',1)")
            db.execute("""INSERT INTO cms_schedule(source,baseline,page,due,actor,status)
                       VALUES (1,1,'',1,'admin@example.test','Pending')""")
        restored = self.directory / "isolated-recovery.sqlite3"
        ops.copy_database(backup, restored, "live", True)
        with closing(sqlite3.connect(restored)) as db:
            self.assertIsNone(db.execute("SELECT * FROM cms_recovery").fetchone())
            self.assertIsNone(db.execute("SELECT * FROM guest_receipts").fetchone())
            self.assertEqual(db.execute("SELECT due,error FROM mcf_jobs WHERE target='demo'").fetchone(),
                             (None, "recovery_review"))
            self.assertEqual(
                db.execute("SELECT status FROM cms_schedule").fetchone()[0], "Cancelled"
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0
            )
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 1)
            self.assertIsNone(
                db.execute("SELECT hash FROM users LIMIT 1").fetchone()[0]
            )
        with self.assertRaises(ValueError):
            ops.copy_database(backup, restored, "live", True)
        self.assertEqual(self.import_demo(self.path).returncode, 0)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM store_migrations").fetchone()[0], len(self.app.store.MIGRATIONS)
        )
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_upgrade(self):
        import sqlite3

        path = self.directory / "old.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(
                "CREATE TABLE instance_mode(id,mode);INSERT INTO instance_mode VALUES(1,'demo');CREATE TABLE subscriptions(email TEXT PRIMARY KEY);INSERT INTO subscriptions VALUES('old@store.test');"
            )
        for _ in range(2):
            result = self.import_demo(path)
            self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM store_migrations").fetchone()[0], len(self.app.store.MIGRATIONS)
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM subscriptions").fetchone()[0], 1
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM consent").fetchone()[0], 0
            )

    def test_permissions_and_rate(self):
        outsider = self.sign_in(EMAIL, PASSWORD, signup=True)
        for key in self.app.store.ADMIN:
            for method in (None, {"action": "save"}):
                self.call("operations/" + key, method, outsider, 403)
        self.call(
            "operations/team",
            {
                "action": "invite",
                "email": "wrong@outside.com",
                "department": "Demo",
                "responsibility": "Test",
                "role": "admin",
            },
            self.admin,
            400,
        )
        self.call(
            "operations/marketing",
            {"action": "seo", "path": "/", "title": "OK", "description": "<svg>"},
            self.admin,
            400,
        )
        for _ in range(15):
            self.call("login", {"email": EMAIL, "password": "incorrect"}, status=401)
        self.call("login", {"email": EMAIL, "password": PASSWORD}, status=429)

    def test_recovery_and_smtp(self):
        import os
        from unittest.mock import Mock

        from store import accounts

        data = {
            "action": "invite",
            "email": EMAIL,
            "department": "Care",
            "role": "driver",
            "responsibility": "Review",
        }
        self.ops("team", data)
        oldlink = self.link()
        uid = self.db.execute(
            "SELECT id FROM users WHERE email=?", (EMAIL,)
        ).fetchone()[0]
        self.ops("team", {"action": "resend", "id": uid})
        self.call("password", {"link": oldlink, "password": PASSWORD}, status=403)
        sent = Mock()
        mail.process(self.app.connect, True, "", sent)
        sent.assert_not_called()
        self.call("password", {"link": self.link(), "password": PASSWORD})
        self.call("access", {"action": "reset", "email": EMAIL})
        self.db.execute("UPDATE challenges SET expires=0")
        self.db.commit()
        self.call("password", {"link": self.link(), "password": PASSWORD}, status=403)
        self.call("access", {"action": "reset", "email": EMAIL})
        while mail.process(self.app.connect, True, "", sent):
            pass
        sent.assert_called_once()
        link = sent.call_args.args[0].get_content().split("#access=")[1].strip()
        self.call("password", {"link": link, "password": PASSWORD + "2"})
        cookie = self.sign_in(EMAIL, PASSWORD + "2")
        self.ops("team", data | {"id": uid, "role": "admin", "action": "edit"})
        self.call("operations/team", cookie=cookie, status=403)
        self.call("operations/team", cookie=self.sign_in(EMAIL, PASSWORD + "2"))
        with (
            patch.dict(
                os.environ,
                MAIL_HOST="mail.test",
                MAIL_USER="sender",
                MAIL_PASSWORD="fake",
                MAIL_FROM="sender@fake.test",
            ),
            patch.object(mail.smtplib, "SMTP_SSL") as smtp,
        ):
            self.assertTrue(mail.configured())
            mail.deliver(sent.call_args.args[0])
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
        self.assertNotIn(link, str(self.ops("mail")))
        self.assertTrue(accounts.signed(self.db, True, "example"))

    def test_failed_checkout_and_cancel(self):
        import hmac
        import time

        order = self.order()
        self.call("demo-pay", {"token": order["tracking"], "outcome": "decline"})
        self.call("demo-pay", {"token": order["tracking"], "outcome": "cancel"})
        self.call("demo-pay", {"token": order["tracking"]}, status=409)
        order = self.order()
        self.app.reserve_stock(self.db, order["id"], json.loads(order["items"]))
        self.db.execute(
            "UPDATE orders SET session='session' WHERE id=?", (order["id"],)
        )
        self.db.commit()
        event = {
            "type": "checkout.session.async_payment_failed",
            "livemode": False,
            "data": {
                "object": {"id": "session", "metadata": {"order_id": order["id"]}}
            },
        }
        stamp = str(int(time.time()))
        sig = hmac.digest(
            self.app.WEBHOOK_SECRET.encode(),
            (stamp + "." + json.dumps(event)).encode(),
            "sha256",
        ).hex()
        with (
            patch.object(self.app, "DEMO", False),
            patch.object(self.app, "STRIPE_KEY", "sk_test_fixture"),
        ):
            status = self.request(
                "/api/stripe/webhook",
                event,
                headers={"Stripe-Signature": "t=" + stamp + ",v1=" + sig},
            )[0]
        self.assertEqual(status, 200)
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id='cube'").fetchone()[0],
            9,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT payment FROM orders WHERE id=?", (order["id"],)
            ).fetchone()[0],
            "failed",
        )

    def test_config_and_restart(self):
        import secrets

        settings = {
            "DEMO_MODE": "0",
            "PUBLIC_URL": "https://unit.test",
            "ADMIN_EMAIL": "ops@sample.test",
            "DRIVER_EMAIL": "driver@sample.test",
            "ADMIN_PASSWORD": secrets.token_hex(16),
            "DRIVER_PASSWORD": secrets.token_hex(16),
            "MAIL_HOST": "smtp.test",
            "MAIL_FROM": "sender@sample.test",
            "MAIL_USER": "mock",
            "MAIL_PASSWORD": "fake",
            "ACCOUNT_SECRET": secrets.token_hex(32),
            "STRIPE_SECRET_KEY": "sk_test_fixture",
            "STRIPE_WEBHOOK_SECRET": "whsec_fixture",
            "BACKUP_DIR": str(self.directory),
            "INVOICE_ISSUER": "Example Store",
        }
        test_path = self.directory / "test-mode.sqlite3"
        for _ in range(2):
            result = self.import_demo(test_path, **settings)
            self.assertEqual(result.returncode, 0, result.stderr)
        for override in [
            {"PUBLIC_URL": "http://unit.test"},
            {"ACCOUNT_SECRET": ""},
            {"STRIPE_SECRET_KEY": "sk_live_fixture", "STRIPE_LIVE_AUTHORIZED": "1"},
        ]:
            result = self.import_demo(test_path, **(settings | override))
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(settings["ACCOUNT_SECRET"], result.stderr)

    def test_provider_partial_and_reconciliation(self):
        order = self.paid()
        oid = order["id"]
        self.ops(
            "parcels",
            {"action": "dispatch", "id": oid, "carrier": "Sample", "tracking": "Q42"},
        )
        self.ops("parcels", {"action": "deliver", "id": oid})
        self.call("return", {"token": order["tracking"], "reason": "Sample"})
        data = {
            "id": oid,
            "action": "partial_refund",
            "quantity": 1,
            "line": 0,
            "restock": True,
            "balance": "0",
        }
        ref = {
            "status": "succeeded",
            "id": "re_fixture",
            "currency": "aud",
            "payment_intent": "demo_" + oid,
            "amount": 1000,
        }
        with (
            patch.object(self.app, "DEMO", False),
            patch.object(self.app, "stripe", return_value=ref) as provider,
        ):
            self.call("fulfillment", data, self.admin)
            self.call("fulfillment", data, self.admin, 409)
            self.assertEqual(provider.call_count, 1)
            self.assertEqual(provider.call_args.args[1]["amount"], 1000)
            self.assertEqual(
                self.db.execute(
                    "SELECT stock FROM variants WHERE id='cube'"
                ).fetchone()[0],
                8,
            )
            provider.return_value = {
                "id": "demo_" + oid,
                "status": "succeeded",
                "amount_received": 2995,
                "currency": "aud",
                "latest_charge": {
                    "amount_refunded": 1000,
                    "balance_transaction": {"currency": "aud", "fee": 120, "net": 2875},
                },
            }
            self.ops("payments", {"id": oid, "action": "check"})
            row = self.ops("payments")["orders"][0]
            self.assertEqual(
                (row["status"], row["fee"], row["net"]), ("matched", 120, 2875)
            )
            provider.return_value["latest_charge"]["amount_refunded"] = 0
            self.ops("payments", {"id": oid, "action": "check"})
            self.assertEqual(self.ops("payments")["orders"][0]["status"], "mismatch")

    def test_admin_controls(self):
        self.call("subscribe", {"email": EMAIL})
        self.ops("marketing", {"action": "unsubscribe", "email": EMAIL})
        self.assertEqual(self.ops("marketing")["subscribers"], [])
        self.call("access", {"action": "verify", "email": EMAIL})
        self.call("password", {"link": self.link(), "password": PASSWORD})
        customer = self.sign_in(EMAIL, PASSWORD)
        self.call(
            "profile",
            {
                "action": "address",
                "street": "A",
                "suburb": "B",
                "state": "ACT",
                "postcode": "2600",
            },
            customer,
        )
        aid = self.call("profile", cookie=customer)["addresses"][0]["id"]
        self.call("profile", {"action": "remove", "id": aid}, customer)
        self.assertEqual(self.call("profile", cookie=customer)["addresses"], [])
        self.ops("team", {"action": "disable", "id": self.ops("team")["self"]}, 409)
        self.assertTrue(self.ops("team")["activity"])

    def test_migration_rollback(self):
        import sqlite3

        from store import migrate

        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE instance_mode(mode)")
            db.execute("CREATE TABLE employees(id)")
            with self.assertRaises(sqlite3.OperationalError), db:
                db.execute("BEGIN IMMEDIATE")
                migrate(db)
            self.assertIsNone(
                db.execute(
                    "SELECT name FROM sqlite_schema WHERE name='outbox'"
                ).fetchone()
            )
