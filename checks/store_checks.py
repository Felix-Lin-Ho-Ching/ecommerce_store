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
