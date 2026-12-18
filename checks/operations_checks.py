"""Regression tests for owner and shopper workflows. No external credentials or provider calls."""

import base64
import hmac
import json
import os
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from checks import market_checks as us
from store import accounts, carrier, jobs, mail, supply, workspace
from store.common import Invalid

SKU = us.SKU
V = {"variant": SKU}
EMAIL = us.CART["email"]
PASS = "fictional shopper password"


class OperationsChecks(us.USFixture):
    def shop(self, path, data=None, status=200, cookie=None):
        code, _, raw = self.request("/api/" + path, data, cookie=cookie or self.buyer)
        self.assertEqual(code, status, raw[:320])
        return json.loads(raw)

    def login(self):
        self.buyer = self.sign_in(EMAIL, PASS, signup=True)

    def create(self, outcome="approve", **extra):
        cart = us.CART | extra
        q = self.shop("checkout-quote", cart)
        result = self.shop("checkout", cart | {"expected": q})
        self.call("demo-pay", {"token": result["tracking"], "outcome": outcome})
        data = self.shop("track?token=" + result["tracking"])
        return data["id"], result["tracking"]

    def test_private_basket_survives_two_sessions_and_payment(self):
        self.login()
        session = self.sign_in(EMAIL, PASS)
        payload = V | {"action": "change", "delta": 1}
        self.shop("basket", payload)
        self.shop("basket", payload, cookie=session)
        self.assertEqual(self.shop("basket")["items"], {SKU: 2})
        self.assertFalse(self.call("basket")["items"])
        self.create()
        self.assertFalse(self.shop("basket")["items"])
        self.shop("basket", payload)
        self.ops("studio", {"action": "draft", "product": SKU})
        info = self.shop("basket")
        self.assertIn("Test puzzle", info["changes"][0])
        self.assertFalse(info["items"])
        self.shop("basket", {"action": "dismiss"})
        self.assertFalse(self.shop("basket")["changes"])

    def test_catalog_release_rollback_and_csv(self):
        self.assertEqual(self.request("/products/missing")[0], 404)
        self.ops("studio", {"action": "duplicate", "product": SKU})
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM products WHERE active=0").fetchone()[
                0
            ],
            1,
        )
        data = "sku,name,category,series,description,feature,price_cents\nBOOK-01,Notebook,Home,Paper,Page,Plain,500"
        self.ops("studio", {"action": "import", "csv": data + "\ninvalid"}, 400)
        self.assertFalse(
            self.db.execute("SELECT 1 FROM variants WHERE sku='BOOK-01'").fetchone()
        )
        self.ops("studio", {"action": "import", "csv": data})
        self.assertTrue(
            any(v["sku"] == "BOOK-01" for v in self.ops("studio")["variants"])
        )
        due = datetime.now(UTC) + timedelta(days=1)
        self.ops(
            "studio",
            {
                "action": "schedule",
                "due": due.strftime("%Y-%m-%dT%H:%M"),
                "product": SKU,
            },
        )
        self.assertEqual(self.request("/products/" + SKU)[0], 404)
        with self.db:
            supply.publish(self.db, int(time.time() + 86401))
        self.assertEqual(self.request("/products/" + SKU)[0], 200)
        self.ops(
            "studio",
            V
            | {
                "action": "style",
                "was": 1200,
                "threshold": 3,
                "colour": "Green",
                "barcode": "987",
            },
        )
        with self.db:
            self.db.execute(
                "INSERT INTO variants VALUES('cheap',?,'Small','OUT',300,0,1)", (SKU,)
            )
        p = next(p for p in self.call("catalog")["products"] if p["id"] == SKU)
        self.assertEqual(p["price"], 1000)
        self.assertEqual(p["variants"][0]["was"], 1200)

    def test_staff_access_and_totp(self):
        self.assertIn("checks", self.ops("readiness"))
        for name in workspace.MODULES:
            self.call("operations/" + name, status=403)
        with self.db:
            self.app.add_user(self.db, EMAIL, PASS, "staff")
        uid = self.db.execute(
            "SELECT id FROM users WHERE email=?", (EMAIL,)
        ).fetchone()[0]
        staff = self.sign_in(EMAIL, PASS)
        self.shop("operations/supply", status=403, cookie=staff)
        self.ops("readiness", {"action": "permissions", "staff": uid, "supply": "on"})
        self.assertIsNone(self.shop("me", cookie=staff)["user"])
        staff = self.sign_in(EMAIL, PASS)
        self.shop("operations/supply", cookie=staff)
        self.shop("operations/books", status=403, cookie=staff)
        self.shop("operations/readiness", status=403, cookie=staff)
        self.shop("manage-catalog", status=403, cookie=staff)
        key = b"12345678901234567890"
        login = {"email": EMAIL, "password": PASS}
        with patch.dict(
            os.environ,
            STAFF_TOTP_KEYS_JSON=json.dumps({EMAIL: base64.b32encode(key).decode()}),
        ):
            self.call("login", login, 401)
            digest = hmac.digest(
                key, (int(time.time()) // 30).to_bytes(8, "big"), "sha1"
            )
            off = digest[-1] & 15
            login["otp"] = str(
                (int.from_bytes(digest[off : off + 4], "big") & 0x7FFFFFFF) % 1000000
            ).zfill(6)
            self.call("login", login)
            self.call("login", login, 401)

    def test_stock_purchases_kits_and_lots(self):
        self.ops("supply", {"action": "warehouse", "name": "North"})
        self.ops(
            "supply", {"action": "supplier", "name": "Paper Ltd", "contact": EMAIL}
        )
        self.ops(
            "supply",
            V
            | {
                "action": "purchase",
                "qty": 5,
                "cost": 400,
                "supplier": 1,
                "warehouse": 2,
            },
        )
        receive = {"action": "receive", "id": 1, "lot": "A"}
        self.ops("supply", receive)
        self.ops("supply", receive, 409)
        self.ops(
            "supply",
            V
            | {"action": "transfer", "source": 2, "warehouse": 1, "lot": "A", "qty": 2},
        )
        self.assertEqual(sum(b["qty"] for b in self.ops("supply")["bins"]), 5)
        with self.db:
            self.db.execute(
                "INSERT INTO variants VALUES('kit',?,'Kit','KIT',2400,0,1)", (SKU,)
            )
        self.ops(
            "supply", {"action": "component", "variant": "kit", "part": SKU, "qty": 2}
        )
        self.ops("supply", {"action": "assemble", "variant": "kit", "qty": 100}, 409)
        self.ops("supply", {"action": "assemble", "variant": "kit", "qty": 2})
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id=?", (SKU,)).fetchone()[
                0
            ],
            51,
        )
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id='kit'").fetchone()[0],
            2,
        )

    def test_preorder_holds_then_receives(self):
        self.login()
        with self.db:
            self.db.execute("UPDATE variants SET stock=0 WHERE id=?", (SKU,))
        self.ops(
            "supply",
            V
            | {
                "action": "incoming",
                "kind": "Preorder",
                "units": 2,
                "due": "2099-01-01",
            },
        )
        oid, _ = self.create()
        self.call("fulfillment", {"action": "prepare", "id": oid}, 409, True)
        self.ops("supply", {"action": "supplier", "name": "Paper", "contact": EMAIL})
        purchase = V | {
            "action": "purchase",
            "qty": 1,
            "cost": 400,
            "supplier": 1,
            "warehouse": 1,
        }
        self.ops("supply", purchase)
        self.ops("supply", {"action": "receive", "id": 1, "lot": "Batch 1"})
        self.assertEqual(self.ops("supply")["owed"][0]["qty"], 1)
        self.assertEqual(
            self.db.execute("SELECT stock FROM variants WHERE id=?", (SKU,)).fetchone()[
                0
            ],
            0,
        )
        self.call("fulfillment", {"action": "prepare", "id": oid}, 409, True)
        self.ops("supply", purchase)
        self.ops("supply", {"action": "receive", "id": 2, "lot": "Batch 2"})
        self.assertFalse(self.ops("supply")["owed"])
        self.ops("dispatch", {"action": "bulk", "orders": oid})
        self.assertEqual(self.ops("dispatch")["orders"][0]["state"], "prepared")

    def test_delivery_window_is_in_review_and_preserved(self):
        self.login()
        self.ops(
            "readiness", {"action": "setup", "days": 2, "earliest": 4, "latest": 2}, 400
        )
        self.ops(
            "readiness", {"action": "setup", "days": 2, "earliest": 2, "latest": 4}
        )
        window = self.shop("checkout-quote", us.CART)["window"]
        self.assertEqual(
            datetime.fromisoformat(window["latest"])
            - datetime.fromisoformat(window["dispatch"]),
            timedelta(days=4),
        )
        oid, _ = self.create()
        self.assertEqual(
            self.db.execute("SELECT due FROM promises WHERE oid=?", (oid,)).fetchone()[
                0
            ],
            window["dispatch"],
        )

    def test_early_customer_changes_and_cancellation(self):
        self.login()
        oid, _ = self.create()
        other = self.sign_in("other@sample.test", PASS, signup=True)
        self.shop("cases", {"action": "cancel", "id": oid}, 409, other)
        self.shop(
            "cases", {"action": "address", "id": oid, "street": "22 Example Lane"}
        )
        self.assertIn("22 Example", self.ops("dispatch")["orders"][0]["address"])
        self.ops(
            "dispatch",
            {"action": "delay", "id": oid, "due": "2099-01-02", "reason": "Late stock"},
        )
        self.shop("cases", {"action": "accept", "id": oid})
        self.shop("cases", {"action": "cancel", "id": oid})
        self.shop("cases", {"action": "cancel", "id": oid}, 409)
        self.assertEqual(self.ops("dispatch")["orders"][0]["state"], "cancelled")

    def test_packages_support_and_exchange(self):
        self.login()
        oid, token = self.create()
        data = {
            "action": "package",
            "id": oid,
            "carrier": "Example",
            "tracking": "a",
            "qty0": 1,
        }
        self.ops("dispatch", data)
        self.ops("dispatch", data | {"tracking": "b", "qty0": 2}, 400)
        self.ops("dispatch", data | {"tracking": "b"})
        for p in self.ops("dispatch")["packages"]:
            self.ops("dispatch", {"action": "received", "id": oid, "package": p["id"]})
        self.assertEqual(self.call("track?token=" + token)["state"], "delivered")
        self.assertNotIn("packages", self.call("track?token=" + token))
        self.shop(
            "cases",
            {
                "action": "case",
                "kind": "Exchange",
                "id": oid,
                "body": "Different colour",
            },
        )
        case = self.ops("care")["tickets"][0]
        req = {"ticket": case["id"]}
        self.ops("care", req | {"action": "note", "body": "Private"})
        self.ops("care", req | {"action": "reply", "body": "Confirm colour"})
        self.assertNotIn("Private", str(self.shop("cases")))
        self.shop(
            "cases", {"action": "reply", "reference": case["reference"], "body": "Blue"}
        )
        self.ops(
            "care", req | {"action": "decide", "state": "Approved", "body": "Approved"}
        )
        replace = (
            req
            | V
            | {
                "action": "replacement",
                "qty": 1,
                "carrier": "Sample",
                "tracking": "new",
            }
        )
        self.ops("care", replace)
        self.ops("care", replace, 409)
        self.assertEqual(len(self.ops("care")["replacements"]), 1)
        self.shop(
            "shopping",
            {"action": "review", "product": SKU, "score": 5, "body": "Great"},
        )
        review = self.ops("growth")["reviews"][0]
        self.assertNotIn("Great", str(self.call("catalog")))
        self.ops(
            "growth",
            {
                "action": "moderate",
                "customer": review["customer"],
                "product": SKU,
                "status": "Published",
            },
        )
        self.assertIn("Great", str(self.call("catalog")))

    def test_labels_and_ambiguous_purchase(self):
        self.login()
        oid, _ = self.create()
        rates = {
            "id": oid,
            "action": "rates",
            "kind": "outbound",
            "width": 6,
            "length": 8,
            "height": 2,
            "weight": 8,
        }
        with patch.dict(os.environ, SHIPPO_TOKEN=""):
            self.ops("dispatch", rates)
            rate = self.ops("dispatch")["quotes"][0]["id"]
            label = {"id": oid, "action": "label", "rate": rate}
            self.ops("dispatch", label)
            self.ops("dispatch", label, 409)
            key = self.ops("dispatch")["labels"][0]["id"]
            self.ops("dispatch", {"action": "track", "label": key, "id": oid})
            self.ops("dispatch", rates | {"kind": "return"}, 409)
            self.ops("dispatch", rates)
            rate = self.ops("dispatch")["quotes"][0]["id"]
        with (
            patch.dict(os.environ, SHIPPO_TOKEN="shippo_test_fixture"),
            patch.object(
                carrier, "request", side_effect=Invalid("Unconfirmed", 502)
            ) as send,
        ):
            self.ops("dispatch", label | {"rate": rate}, 502)
            self.ops("dispatch", label | {"rate": rate}, 409)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(len(self.ops("dispatch")["pending"]), 1)
            evidence = {
                "action": "reconcile_label",
                "rate": rate,
                "id": oid,
                "outcome": "Not purchased",
                "reference": "mock confirmation",
            }
            self.ops("dispatch", evidence)
            self.assertFalse(self.ops("dispatch")["pending"])
            self.ops("dispatch", evidence, 409)
            self.assertEqual(send.call_count, 1)

    def test_deals_gift_and_credit(self):
        self.login()
        promo = V | {
            "action": "deal",
            "kind": "Pairs",
            "days": 3,
            "minimum": 0,
            "code": "PAIR",
        }
        self.ops("growth", promo)
        self.assertEqual(
            self.call("checkout-quote", us.CART | {"coupon": "PAIR"})["discount"], 1000
        )
        self.ops("growth", promo | {"kind": "Shipping", "code": "POST"})
        self.assertEqual(
            self.call("checkout-quote", us.CART | {"coupon": "POST"})["shipping"], 0
        )
        self.ops("growth", {"action": "gift", "email": EMAIL, "amount": 500})
        payload = json.loads(
            self.db.execute(
                "SELECT payload FROM outbox WHERE kind='service'"
            ).fetchone()[0]
        )
        claim = {"action": "voucher", "code": payload["detail"].splitlines()[-1]}
        self.shop("shopping", claim)
        self.shop("shopping", claim, 409)
        self.create(outcome="cancel", credit="on")
        self.assertEqual(self.shop("basket")["credit"], 500)
        self.create(credit="on")
        self.assertEqual(self.shop("basket")["credit"], 0)

    def test_accounting(self):
        self.ops(
            "books",
            {
                "action": "expense",
                "category": "Packing",
                "amount": 800,
                "note": "Example",
            },
        )
        settlement = {
            "action": "settle",
            "paid": 6000,
            "fees": 220,
            "reference": "Test",
            "date": self.ops("books")["end"],
        }
        self.ops("books", settlement)
        self.ops("books", settlement, 409)
        self.assertEqual(self.ops("books")["result"], -1020)
        self.login()
        self.create()
        entries = self.ops("books")["journal"]
        self.assertTrue(any(row["reference"].startswith("INV-") for row in entries))
        for ref in {entry["reference"] for entry in entries}:
            self.assertEqual(
                sum(
                    row["debit_cents"] - row["credit_cents"]
                    for row in entries
                    if row["reference"] == ref
                ),
                0,
            )

    def test_alerts_privacy_and_feedback(self):
        self.login()
        self.shop("shopping", V | {"action": "watch", "product": SKU})
        self.shop("shopping", {"action": "wish", "product": SKU})
        self.assertIn(SKU, self.shop("basket")["wishes"])
        with self.db:
            jobs.maintenance(self.db, True, "http://localhost", int(time.time()))
        self.assertFalse(self.shop("basket")["watches"])
        with patch.dict(os.environ, MAIL_EVENTS_KEY="x" * 32), self.db:
            data = {"event": "hard_bounce", "email": EMAIL}
            with self.assertRaises(Invalid):
                jobs.feedback(self.db, data, "", False)
            jobs.feedback(self.db, data, "Bearer " + "x" * 32, False)
            row = self.db.execute(
                "SELECT * FROM outbox WHERE kind='restock'"
            ).fetchone()
            self.assertIsNone(mail.compose(self.db, row, True, "http://localhost"))

    def deliver(self, oid):
        self.ops(
            "dispatch",
            {
                "action": "package",
                "id": oid,
                "carrier": "Demo",
                "tracking": "package-" + oid,
                "qty0": 2,
            },
        )
        parcel = next(p for p in self.ops("dispatch")["packages"] if p["oid"] == oid)
        self.ops("dispatch", {"action": "received", "id": oid, "package": parcel["id"]})

    def test_deleted_identity_cannot_inherit_cases_or_reply(self):
        self.login()
        oid, _ = self.create()
        ref = self.shop(
            "cases",
            {"action": "case", "kind": "Support", "id": oid, "body": "Earlier inquiry"},
        )["reference"]
        ticket = self.ops("care")["tickets"][0]["id"]
        reply = {"action": "reply", "ticket": ticket, "body": "Private response"}
        self.ops("care", reply)
        inquiry = self.shop(
            "support", {"email": EMAIL, "detail": "Signed-in question"}
        )["id"]
        self.assertEqual(
            {t["reference"] for t in self.shop("cases")["tickets"]}, {ref, inquiry}
        )
        other = self.sign_in("different@sample.test", PASS, signup=True)
        self.assertFalse(self.shop("cases", cookie=other)["tickets"])
        self.shop("profile", {"action": "delete", "password": PASS})
        self.assertIsNone(self.shop("me")["user"])
        self.login()
        self.assertEqual(self.shop("cases")["tickets"], [])
        for identifier in (ref, inquiry):
            self.shop(
                "cases",
                {
                    "action": "reply",
                    "reference": identifier,
                    "body": "Must not be sent",
                },
                404,
            )
        self.ops("care", reply, 409)
        self.assertEqual(len(self.ops("care")["tickets"]), 2)

    def test_unclaimed_guest_cases_and_labels_require_receipt(self):
        quote = self.call("checkout-quote", us.CART)
        token = self.call("checkout", us.CART | {"expected": quote})["tracking"]
        self.call("demo-pay", {"token": token, "outcome": "approve"})
        oid = self.call("track?token=" + token)["id"]
        self.deliver(oid)
        self.call("return", {"token": token, "reason": "Guest return"})
        ref = self.ops("care")["tickets"][0]["reference"]
        with self.db:
            self.db.execute(
                "INSERT INTO labels(id,oid,kind,url,tracking,carrier) VALUES('L',?,'return','https://example.test/label','X','Test')",
                (oid,),
            )
        self.login()
        self.assertFalse(self.shop("cases")["tickets"])
        reply = {"action": "reply", "reference": ref, "body": "About my parcel"}
        self.shop("cases", reply, 404)
        order = self.db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        self.shop(
            "profile",
            {
                "action": "claim",
                "order": oid,
                "code": accounts.receipt_code(self.db, True, order),
            },
        )
        thread = self.shop("cases")["tickets"][0]
        self.assertEqual(thread["reference"], ref)
        self.assertEqual(thread["labels"][0]["tracking"], "X")
        self.shop("cases", reply)

    def test_receipt_address_is_not_case_owner(self):
        self.login()
        alternate = "receipt@sample.test"
        oid, token = self.create(email=alternate)
        self.shop(
            "cases", {"action": "address", "id": oid, "street": "22 Example Lane"}
        )
        self.deliver(oid)
        self.call("return", {"token": token, "reason": "Exchange request"})
        tickets = self.shop("cases")["tickets"]
        self.assertEqual({c["kind"] for c in tickets}, {"address", "Return"})
        other = self.sign_in(alternate, PASS, signup=True)
        self.assertFalse(self.shop("cases", cookie=other)["tickets"])
        for ticket in tickets:
            reply = {
                "action": "reply",
                "reference": ticket["reference"],
                "body": "Follow up",
            }
            self.shop("cases", reply, 404, other)
            self.shop("cases", reply)
            self.ops(
                "care",
                {"action": "reply", "ticket": ticket["id"], "body": "Owner only"},
            )
        recipients = self.db.execute(
            "SELECT recipient FROM outbox WHERE payload LIKE '%Owner only%'"
        ).fetchall()
        self.assertEqual([r[0] for r in recipients], [EMAIL, EMAIL])

    def test_partial_receipts_retire_unsold_forecast_once(self):
        self.login()
        with self.db:
            self.db.execute("UPDATE variants SET stock=0 WHERE id=?", (SKU,))
        self.ops(
            "supply",
            V
            | {
                "action": "incoming",
                "kind": "Preorder",
                "units": 5,
                "due": "2099-01-01",
            },
        )
        self.create()
        self.ops("supply", {"action": "supplier", "name": "Paper", "contact": EMAIL})
        for rid, qty, free, owed in [(1, 1, 0, 1), (2, 3, 2, 0), (3, 1, 3, 0)]:
            self.ops(
                "supply",
                V
                | {
                    "action": "purchase",
                    "qty": qty,
                    "cost": 400,
                    "supplier": 1,
                    "warehouse": 1,
                },
            )
            self.ops(
                "supply", {"action": "receive", "id": rid, "lot": "Batch " + str(rid)}
            )
            state = self.ops("supply")
            self.assertEqual(sum(r["qty"] for r in state["owed"]), owed)
            self.assertEqual(
                self.db.execute(
                    "SELECT stock FROM variants WHERE id=?", (SKU,)
                ).fetchone()[0],
                free,
            )
            v = next(
                v
                for p in self.call("catalog")["products"]
                for v in p["variants"]
                if v["id"] == SKU
            )
            self.assertEqual(v["stock"], 3)
            self.shop("checkout-quote", us.CART | {"items": {SKU: 4}}, 409)
        self.assertNotIn("arrival", v)
        self.create(items={SKU: 3})
        self.assertFalse(self.ops("supply")["owed"])
        self.shop("checkout-quote", us.CART | {"items": {SKU: 1}}, 409)

    def test_cancelling_old_order_does_not_reopen_a_closed_offer(self):
        self.login()
        with self.db:
            self.db.execute("UPDATE variants SET stock=0 WHERE id=?", (SKU,))
        offer = V | {
            "action": "incoming",
            "kind": "Backorder",
            "units": 2,
            "due": "2099-01-01",
        }
        self.ops("supply", offer)
        oid, _ = self.create()
        self.ops("supply", offer | {"units": 0})
        self.shop("cases", {"action": "cancel", "id": oid})
        for action in ("refund", "restock"):
            self.call("fulfillment", {"action": action, "id": oid}, 200, True)
        self.assertFalse(self.ops("supply")["owed"])
        self.shop("checkout-quote", us.CART, 409)

    def test_another_device_changes_cart_before_and_after_checkout(self):
        self.login()
        second = self.sign_in(EMAIL, PASS)
        add = V | {"action": "change", "delta": 1}
        for _ in range(2):
            self.shop("basket", add)
        quote = self.shop("checkout-quote", us.CART)
        self.shop("basket", add, cookie=second)
        self.shop("checkout", us.CART | {"expected": quote}, 409)
        self.assertEqual(self.shop("basket")["items"], {SKU: 3})
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM orders").fetchone()[0], 0
        )
        cart = us.CART | {"items": {SKU: 3}}
        revised = self.shop("checkout-quote", cart)
        result = self.shop("checkout", cart | {"expected": revised})
        self.shop("basket", add, cookie=second)
        self.call("demo-pay", {"token": result["tracking"], "outcome": "approve"})
        self.assertEqual(self.shop("basket")["items"], {SKU: 1})

        single = us.CART | {"items": {SKU: 1}}
        checkout = self.shop(
            "checkout", single | {"expected": self.shop("checkout-quote", single)}
        )
        self.shop("basket", add | {"delta": -1}, cookie=second)
        for _ in range(2):
            self.shop("basket", add, cookie=second)
        self.call("demo-pay", {"token": checkout["tracking"], "outcome": "approve"})
        self.assertEqual(self.shop("basket")["items"], {SKU: 2})

    def test_staff_complete_only_own_tasks(self):
        with self.db:
            self.app.add_user(self.db, EMAIL, PASS, "staff")
            self.app.add_user(self.db, "second@sample.test", PASS, "staff")
        uid = self.db.execute(
            "SELECT id FROM users WHERE email=?", (EMAIL,)
        ).fetchone()[0]
        self.ops("readiness", {"action": "permissions", "staff": uid, "supply": "on"})
        self.buyer = self.sign_in(EMAIL, PASS)
        other = self.sign_in("second@sample.test", PASS)
        self.ops(
            "team", {"action": "assign", "id": uid, "description": "Check receipt"}
        )
        task = self.shop("tasks")["tasks"][0]
        self.assertEqual(task["description"], "Check receipt")
        self.assertFalse(self.shop("tasks", cookie=other)["tasks"])
        self.shop("tasks", {"id": task["id"]}, 404, other)
        self.shop("tasks", {"id": task["id"]})
        self.assertFalse(self.shop("tasks")["tasks"])
        self.shop("operations/books", status=403)

    def test_open_ticket_and_entire_thread_remain_reachable(self):
        self.login()
        ref = self.shop("support", {"email": EMAIL, "detail": "Unresolved"})["id"]
        with self.db:
            self.db.execute("UPDATE cases SET updated=datetime('now','-5 days')")
            self.db.execute(
                "INSERT INTO messages(ticket,author,body,internal) SELECT id,'Customer','Original text',0 FROM cases"
            )
            self.db.executemany(
                "INSERT INTO cases(kind,email,summary,state,priority,reference) VALUES('Support',?,'Later','Closed','Normal',?)",
                [(EMAIL, "REQ-demo-" + str(x)) for x in range(300)],
            )
            self.db.executemany(
                "INSERT INTO messages(ticket,author,body,internal) VALUES(2,'Support','Later',0)",
                [()] * 605,
            )
        result = self.ops("care")
        self.assertEqual(result["total"], 301)
        self.assertEqual(result["tickets"][0]["reference"], ref)
        self.assertIn("Original text", [m["body"] for m in result["messages"]])
        self.assertEqual(self.ops("care?queue=open")["total"], 1)
        seen: set[int] = set()
        for page in range(1, result["pages"] + 1):
            items = self.ops("care?page=" + str(page))["tickets"]
            seen.update(t["id"] for t in items)
        self.assertEqual(len(seen), 301)
        self.assertEqual(self.ops("care?queue=closed")["total"], 300)
        self.ops("care?page=-1", status=400)
        self.ops("care?queue=unknown", status=400)

    def test_existing_cart_and_inquiries_after_upgrade(self):
        # Replay the migration against a populated version 13 snapshot in memory.
        import sqlite3
        from contextlib import closing

        from store import MIGRATIONS, desk, migrate, retail

        with closing(sqlite3.connect(":memory:")) as db, db:
            db.row_factory = sqlite3.Row
            db.executescript(
                """CREATE TABLE store_migrations(version INTEGER PRIMARY KEY);
                INSERT INTO store_migrations VALUES(13);
                CREATE TABLE gallery(id TEXT PRIMARY KEY,product_id TEXT,label TEXT,photo BLOB);
                CREATE TABLE orders(id TEXT PRIMARY KEY,customer_id INTEGER); INSERT INTO orders VALUES('prior',1);
                """
                + MIGRATIONS[12]
                + ";"
            )
            db.execute(
                "INSERT INTO baskets VALUES('customer:1','paper','Paper kit',2,unixepoch())"
            )
            db.execute("INSERT INTO incoming VALUES('paper','Preorder','2099-01-01',3)")
            db.execute("INSERT INTO owed VALUES('prior','paper',1)")
            db.execute(
                "INSERT INTO cases(email,reference) VALUES(?,'legacy')", (EMAIL,)
            )
            db.execute(
                "INSERT INTO cases(oid,email,reference) VALUES('prior','other@sample.test','known')"
            )
            migrate(db)
            migrate(db)
            account = {"id": 1, "email": EMAIL, "role": "customer"}
            self.assertEqual(
                [c["reference"] for c in desk.portal(db, account)["tickets"]], ["known"]
            )
            cart = retail.contents(db, "customer:1")
            self.assertEqual(cart[0]["qty"], 2)
            self.assertTrue(cart[0]["line_id"])
            self.assertEqual(db.execute("SELECT units FROM incoming").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT qty FROM owed").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
