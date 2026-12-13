"""Independent HTTP exercises of store operations, using synthetic goods only."""

import json
from contextlib import closing
from unittest.mock import patch

from checks.security_checks import StorefrontFixture
from store import mail

EMAIL = "sam@customer.test"
PASSWORD = "sample password 123!"


class StoreChecks(StorefrontFixture):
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
        inbox = []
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
