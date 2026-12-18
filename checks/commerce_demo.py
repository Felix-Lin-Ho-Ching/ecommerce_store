"""Loopback browser fixture. Share the synthetic mailbox only over private stdin/stdout."""

import os
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread


def main():
    for key in list(os.environ):
        if key.startswith(
            (
                "MCF_",
                "STRIPE_",
                "ANET_",
                "PAYMENT_GATEWAY",
                "CREDENTIALS_DIRECTORY",
                "MAIL_",
                "FOAMFIELD_",
                "ADMIN_",
                "DRIVER_",
                "SHIPPO_",
                "STAFF_",
                "OFFSITE_",
                "STORE_ALERT_",
                "STORE_MONITORING",
            )
        ):
            os.environ.pop(key)
    with TemporaryDirectory() as folder:
        os.environ.update(
            STORE_MARKET="US" if "--us" in sys.argv else "AU",
            DEMO_MODE="1",
            DEMO_SAMPLE_CATALOG="0" if "--clean" in sys.argv else "1",
            MCF_MODE="disabled",
            PUBLIC_URL="",
            DATABASE_PATH=str(Path(folder) / "commerce.sqlite3"),
        )
        if "--gateway" in sys.argv:
            from checks.publishing_demo import settings
            from checks.release_checks import ENV

            os.environ.update(settings(folder))
            os.environ.update(ENV)
            os.environ.update(
                STORE_MARKET="US",
                APPROVED_SKUS="TEST-CUBE",
                BILLING_DESCRIPTOR="PAPER TEST",
            )
        import server
        from store.accounts import signed

        if "--gateway" in sys.argv:
            from checks.market_checks import DEST, RULE, ZONE
            from checks.release_checks import response

            # No provider traffic. Only the browser-side hosted form fixture submits a token.
            server.store.authorize.request = lambda *args, **kwargs: response("654")
            server.store.mail.run = lambda *args: None
            with closing(server.connect()) as db, db:
                db.execute(
                    """INSERT INTO products(id,name,category,series,price,image,description,feature,photo)
                    VALUES('book','Paper book','Books','Craft',1000,'/product-photos/book/test.webp','Sample book','Small',?)""",
                    ((server.PUBLIC / "hero.webp").read_bytes(),),
                )
                db.execute(
                    "INSERT INTO variants VALUES('book','book','Standard','TEST-CUBE',1000,8,1)"
                )
                s = server.store
                user = {"email": "fixture@store.test"}
                s.market.change(
                    db,
                    user,
                    False,
                    DEST
                    | {
                        "action": "business",
                        "company": "Paper Test",
                        "email": "sales@store.test",
                        "phone": "555-0100",
                        "showContact": "on",
                        "timezone": "America/New_York",
                    },
                )
                s.market.change(db, user, False, ZONE)
                s.market.rate_change(db, RULE)
                review = s.eligibility.reviews(db)["book"]
                s.eligibility.save(
                    db, user, dict(review, variant="book", age=0, route="store")
                )

        if "--privacy" in sys.argv:
            with closing(server.connect()) as db, db:
                server.add_user(
                    db, "member@sample.test", "fictional session password", "customer"
                )
                server.add_user(
                    db, "employee@sample.test", "fictional session password", "staff"
                )
                db.execute("""INSERT INTO addresses(user_id,street,suburb,state,postcode)
                    SELECT id,'34 Fictional Avenue','Boston','MA','02108' FROM users WHERE email='member@sample.test'""")
                db.execute("""INSERT INTO tasks(assignee,description)
                    SELECT id,'Check sample parcels' FROM users WHERE email='employee@sample.test'""")
                db.execute("""INSERT INTO cases(kind,email,summary,state,priority,reference,updated)
                    VALUES('Support','member@sample.test','Earlier task','Open','Normal','REQ-EARLY','2025-01-01')""")
                db.executemany(
                    """INSERT INTO cases(kind,email,summary,state,priority,reference)
                    VALUES('Support','member@sample.test','Resolved','Closed','Normal',?)""",
                    [(f"REQ-closed-{i}",) for i in range(300)],
                )
        if "--cart" in sys.argv:
            from checks.market_checks import ZONE

            with closing(server.connect()) as db, db:
                db.executemany(
                    "INSERT INTO products(id,name,category,series,price,image,description,feature) VALUES(?,?,?,?,?,?,?,?)",
                    [
                        (
                            k,
                            k.title(),
                            "Home",
                            "Craft",
                            1000,
                            "",
                            "Synthetic example",
                            "Original art",
                        )
                        for k in ("notebook", "puzzle", "cards")
                    ],
                )
                db.executemany(
                    "INSERT INTO variants VALUES (?,?,?,?,?,?,1)",
                    [
                        ("notebook", "notebook", "A6", "SMALL", 1000, 0),
                        ("large", "notebook", "A5", "LARGE", 2000, 5),
                        ("puzzle", "puzzle", "Standard", "SKY", 1500, 8),
                        ("cards", "cards", "Standard", "DECK", 500, 0),
                    ],
                )
                user = {"email": "test@example.test"}
                server.store.market.change(db, user, True, ZONE | {"method": "local"})
                review = server.store.eligibility.reviews(db)["puzzle"]
                server.store.eligibility.save(
                    db,
                    user,
                    dict(
                        review,
                        variant="puzzle",
                        age=0,
                        route="special",
                        restricted="on",
                    ),
                )
        with server.StorefrontServer(("127.0.0.1", 0), server.Handler) as http:
            if "--gateway" in sys.argv:
                server.BASE = f"http://127.0.0.1:{http.server_port}"
            thread = Thread(target=http.serve_forever)
            thread.start()
            print("http://127.0.0.1:" + str(http.server_port), flush=True)
            try:
                for line in sys.stdin:
                    with closing(server.connect()) as db:
                        if "--cart" in sys.argv and line.strip() == "archive":
                            with db:
                                db.execute(
                                    "UPDATE products SET active=0 WHERE id='puzzle'"
                                )
                            print("archived", flush=True)
                            continue
                        row = db.execute(
                            "SELECT id FROM challenges WHERE email=?", (line.strip(),)
                        ).fetchone()
                        print("/#access=" + signed(db, True, row[0]), flush=True)
            finally:
                http.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
