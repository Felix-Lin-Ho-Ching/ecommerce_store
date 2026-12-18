"""Storefront merchandising and durable carts. A cart never reserves stock."""

import json
import time

from auth import token_verifier

from .common import check, field, number, rows

SCHEMA = """
CREATE TABLE gift_codes(digest TEXT PRIMARY KEY,email TEXT,amount INTEGER,used INTEGER DEFAULT 0);
CREATE TABLE baskets(owner TEXT,variant TEXT,name TEXT,qty INTEGER,updated INTEGER,PRIMARY KEY(owner,variant));
CREATE TABLE basket_orders(oid TEXT PRIMARY KEY,owner TEXT,items TEXT);
CREATE TABLE wishes(customer INTEGER,product TEXT,PRIMARY KEY(customer,product));
CREATE TABLE watches(customer INTEGER,variant TEXT,PRIMARY KEY(customer,variant));
CREATE TABLE reviews(customer INTEGER,product TEXT,score INTEGER,body TEXT,status TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(customer,product));
CREATE TABLE releases(product TEXT PRIMARY KEY,due INTEGER,actor TEXT);
CREATE TABLE product_files(product TEXT PRIMARY KEY,source TEXT,rights TEXT,safety TEXT);
CREATE TABLE merchandising(variant TEXT PRIMARY KEY,was INTEGER,colour TEXT,size TEXT,photo TEXT,barcode TEXT,threshold INTEGER);
CREATE UNIQUE INDEX codes ON merchandising(barcode) WHERE barcode<>'';
CREATE TABLE promotions(code TEXT PRIMARY KEY,kind TEXT,minimum INTEGER,variant TEXT,starts INTEGER,ends INTEGER);
CREATE TABLE funnel(day TEXT,event TEXT,hits INTEGER,PRIMARY KEY(day,event));
CREATE TABLE reminders(customer INTEGER PRIMARY KEY,enabled INTEGER,last INTEGER);
CREATE TABLE permission_sets(staff INTEGER PRIMARY KEY,permissions TEXT);
CREATE TABLE second_factor(staff INTEGER PRIMARY KEY,step INTEGER);
CREATE TABLE suppliers(id INTEGER PRIMARY KEY,name TEXT UNIQUE,contact TEXT);
CREATE TABLE warehouses(id INTEGER PRIMARY KEY,name TEXT UNIQUE);
INSERT INTO warehouses VALUES(1,'Main');
CREATE TABLE bins(variant TEXT,warehouse INTEGER,lot TEXT,qty INTEGER CHECK(qty>=0),PRIMARY KEY(variant,warehouse,lot));
CREATE TABLE receipts(id INTEGER PRIMARY KEY,supplier INTEGER,warehouse INTEGER,variant TEXT,qty INTEGER,cost INTEGER,state TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE picks(oid TEXT,variant TEXT,warehouse INTEGER,lot TEXT,qty INTEGER,PRIMARY KEY(oid,variant,warehouse,lot));
CREATE TABLE kits(parent TEXT,part TEXT,qty INTEGER,PRIMARY KEY(parent,part));
CREATE TABLE incoming(variant TEXT PRIMARY KEY,kind TEXT,due TEXT,units INTEGER);
CREATE TABLE owed(oid TEXT,variant TEXT,qty INTEGER,PRIMARY KEY(oid,variant));
CREATE TABLE expenses(id INTEGER PRIMARY KEY,category TEXT,amount INTEGER,note TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE cases(id INTEGER PRIMARY KEY,oid TEXT,kind TEXT,email TEXT,summary TEXT,state TEXT,assignee INTEGER,priority TEXT,updated TEXT DEFAULT CURRENT_TIMESTAMP,reference TEXT UNIQUE);
CREATE TABLE messages(id INTEGER PRIMARY KEY,ticket INTEGER,author TEXT,body TEXT,internal INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE packages(id INTEGER PRIMARY KEY,oid TEXT,carrier TEXT,tracking TEXT,lines TEXT,state TEXT,UNIQUE(carrier,tracking));
CREATE TABLE promises(oid TEXT PRIMARY KEY,due TEXT,delay TEXT);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE suppression(email TEXT PRIMARY KEY,reason TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE automation(id TEXT PRIMARY KEY,last INTEGER,detail TEXT);
CREATE TABLE shipment_quotes(id TEXT PRIMARY KEY,oid TEXT,kind TEXT,rate TEXT,price INTEGER,currency TEXT,expires INTEGER);
CREATE TABLE labels(id TEXT PRIMARY KEY,oid TEXT,kind TEXT,url TEXT,tracking TEXT,carrier TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE disbursements(id INTEGER PRIMARY KEY,reference TEXT UNIQUE,paid INTEGER,fees INTEGER,date TEXT);
CREATE TABLE spend_credits(id INTEGER PRIMARY KEY,customer INTEGER,amount INTEGER,reason TEXT,oid TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP)
"""


def event(db, name):
    check(name in ("product", "add", "review", "checkout", "paid", "search"))
    db.execute(
        """INSERT INTO funnel VALUES(date('now'),?,1)
       ON CONFLICT(day,event) DO UPDATE SET hits=hits+1""",
        (name,),
    )


def decorate(db, products, private=False):
    details = {x["variant"]: x for x in rows(db, "SELECT * FROM merchandising")}
    arrivals = {
        x["variant"]: x
        for x in rows(db, "SELECT * FROM incoming WHERE due>=date('now')")
    }
    feedback: dict[str, list[dict]] = {}
    for r in rows(
        db,
        "SELECT product,score,body FROM reviews WHERE status='Published' ORDER BY created DESC",
    ):
        feedback.setdefault(r.pop("product"), []).append(r)
    for p in products:
        if p["id"] in feedback:
            p["reviews"] = feedback[p["id"]][:50]
        for v in p["variants"]:
            info = details.get(v["id"])
            if info:
                v.update({k: info[k] for k in ("was", "colour", "size")})
                photo = next(
                    (
                        g
                        for g in [p["cover"], *p["gallery"]]
                        if g["url"] == info["photo"] and not g.get("video")
                    ),
                    None,
                )
                if photo:
                    v["photo"] = photo["url"]
            inc = arrivals.get(v["id"])
            if inc and inc["units"] and not private:
                v.update(arrival=inc, onHand=v["stock"])
                v["stock"] += inc["units"]
    prices(products)


def prices(products):
    for p in products:
        active = [v for v in p["variants"] if v.get("active", True)]
        sellable = [v for v in active if v["stock"] > 0]
        if active:
            p["price"] = min(v["price"] for v in sellable or active)


def account(user):
    check(
        user and user["role"] == "customer",
        "Sign in with a customer account first.",
        403,
    )
    return user["id"]


def owner(user, guest):
    return (
        "customer:" + str(user["id"]) if user and user["role"] == "customer" else guest
    )


def contents(db, key):
    return rows(db, "SELECT * FROM baskets WHERE owner=? ORDER BY rowid", (key,))


def change_cart(db, user, guest, products, data=None):
    key = owner(user, guest)
    signed = key != guest
    offers = {v["id"]: (p, v) for p in products for v in p["variants"]}
    now = time.time()
    if data is not None:
        action = field(data, "action")
        check(key, "Please allow cookies to keep a shopping cart.", 409)
        if action == "merge" and signed:
            db.execute(
                """INSERT INTO baskets SELECT ?,variant,name,qty,?,hex(randomblob(16)) FROM baskets WHERE owner=?
                ON CONFLICT(owner,variant) DO UPDATE SET qty=min(20,baskets.qty+excluded.qty),updated=excluded.updated""",
                (key, now, guest),
            )
            db.execute("DELETE FROM baskets WHERE owner=?", (guest,))
            check(
                len(contents(db, key)) <= 100,
                "Reduce the number of items before combining these carts.",
                409,
            )
        elif action == "change":
            vid = field(data, "variant")
            delta = data.get("delta")
            check(type(delta) is int and (delta == -1 or 1 <= delta <= 20))
            previous = db.execute(
                "SELECT qty FROM baskets WHERE owner=? AND variant=?", (key, vid)
            ).fetchone()
            qty = (previous[0] if previous else 0) + delta
            check(
                vid in offers, "This option is no longer listed. Refresh the cart.", 409
            )
            p, v = offers[vid]
            if delta > 0:
                check(qty <= min(20, v["stock"]), "No more units available", 409)
                check(previous or len(contents(db, key)) < 100, "Cart is full.")
                event(db, "add")
            name = p["name"] + (" — " + v["label"] if v["label"] != "Standard" else "")
            if qty > 0:
                db.execute(
                    """INSERT INTO baskets(owner,variant,name,qty,updated,line_id)
                    VALUES(?,?,?,?,?,hex(randomblob(16)))
                    ON CONFLICT(owner,variant) DO UPDATE SET name=excluded.name,
                    qty=excluded.qty,updated=excluded.updated,
                    line_id=CASE WHEN excluded.qty>baskets.qty THEN baskets.line_id ELSE excluded.line_id END""",
                    (key, vid, name, qty, now),
                )
            else:
                db.execute(
                    "DELETE FROM baskets WHERE owner=? AND variant=?", (key, vid)
                )
        elif action == "remove":
            db.execute("DELETE FROM baskets WHERE owner=? AND variant=?", (key,field(data,"variant")))
        elif action == "dismiss":
            db.executemany(
                "DELETE FROM baskets WHERE owner=? AND variant=?",
                (
                    (key, r["variant"])
                    for r in contents(db, key)
                    if r["variant"] not in offers
                ),
            )
        else:
            check(False)
    result = {
        "items": {},
        "changes": [],
        "signed": signed,
        "hasGuest": bool(signed and contents(db, guest)),
    }
    for r in contents(db, key):
        k = r["variant"]
        if k not in offers:
            result["changes"].append(
                r["name"]
                + " is no longer available and has been excluded from your total."
            )
        else:
            result["items"][k] = r["qty"]
            stock = offers[k][1]["stock"]
            if stock < r["qty"]:
                result["changes"].append(
                    f"{r['name']} now has {stock} available. Reduce the quantity to continue."
                )
    if signed:
        uid = user["id"]
        result["credit"] = credit_balance(db, uid)
        result["wishes"] = [
            r[0]
            for r in db.execute("SELECT product FROM wishes WHERE customer=?", (uid,))
        ]
        result["watches"] = [
            r[0]
            for r in db.execute("SELECT variant FROM watches WHERE customer=?", (uid,))
        ]
        result["reminders"] = bool(
            db.execute(
                "SELECT 1 FROM reminders WHERE customer=? AND enabled=1", (uid,)
            ).fetchone()
        )
    return result


def cart_digest(db, key):
    values = [(r["variant"], r["qty"], r["updated"]) for r in contents(db, key)]
    return token_verifier(json.dumps(sorted(values)))


def remember_review(db, review, key):
    if key:
        db.execute(
            "INSERT INTO basket_reviews VALUES(?,?,?,unixepoch())",
            (token_verifier(review), key, cart_digest(db, key)),
        )


def validate_review(db, review, key):
    if not review:
        return
    hashed = token_verifier(review)
    saved = db.execute(
        "SELECT owner,digest FROM basket_reviews WHERE review=?", (hashed,)
    ).fetchone()
    if saved:
        check(
            key == saved["owner"] and cart_digest(db, key) == saved["digest"],
            "Your cart changed after review. Check your cart and review again.",
            409,
        )
        db.execute("DELETE FROM basket_reviews WHERE review=?", (hashed,))


def link_cart(db, oid, key, lines):
    if key:
        quantities = {v["variant"]: v["qty"] for v in lines}
        snapshot = [v for v in contents(db, key) if v["variant"] in quantities]
        check(
            all(quantities[r["variant"]] == r["qty"] for r in snapshot),
            "Cart quantities changed. Review your order again.",
            409,
        )
        if snapshot:
            db.execute(
                "INSERT INTO basket_orders VALUES(?,?,?)",
                (oid, key, json.dumps(snapshot)),
            )


def paid(db, oid):
    event(db, "paid")
    saved = db.execute("SELECT * FROM basket_orders WHERE oid=?", (oid,)).fetchone()
    if saved:
        # Also protect older checkouts created before cart review validation.
        order = db.execute("SELECT items FROM orders WHERE id=?", (oid,)).fetchone()
        quantities = {line.get("variant"): line["qty"] for line in json.loads(order[0])}
        for r in json.loads(saved["items"]):
            if quantities.get(r["variant"]) != r["qty"]:
                continue
            db.execute(
                "DELETE FROM baskets WHERE owner=? AND variant=? AND qty=? AND updated=?",
                (saved["owner"], r["variant"], r["qty"], r["updated"]),
            )
            # Additional units added while payment was pending belong to the
            # next purchase. Never subtract from a removed or reduced line.
            if r.get("line_id"):
                db.execute(
                    """UPDATE baskets SET qty=qty-?,line_id=hex(randomblob(16)),updated=?
                    WHERE owner=? AND variant=? AND line_id=? AND qty>?""",
                    (
                        r["qty"],
                        time.time(),
                        saved["owner"],
                        r["variant"],
                        r["line_id"],
                        r["qty"],
                    ),
                )
        db.execute("DELETE FROM basket_orders WHERE oid=?", (oid,))


def customer(db, user, data):
    uid = account(user)
    action = field(data, "action")
    if action == "voucher":
        return voucher(db, user, data)
    if action == "reminders":
        enabled = number(data, "enabled", 0, 1)
        db.execute(
            "INSERT OR REPLACE INTO reminders VALUES(?,?,?)",
            (uid, enabled, int(time.time())),
        )
        return {"ok": True}
    pid = field(data, "product")
    check(
        db.execute("SELECT 1 FROM storefront_products WHERE id=?", (pid,)).fetchone(),
        "Product unavailable.",
        404,
    )
    if action == "review":
        check(
            db.execute(
                """SELECT 1 FROM orders o,json_each(o.items) j JOIN variants v ON v.id=json_extract(j.value,'$.variant')
            WHERE o.customer_id=? AND o.state='delivered' AND o.payment='paid' AND v.product_id=?""",
                (uid, pid),
            ).fetchone(),
            "Only buyers with a delivered purchase can review this product.",
            403,
        )
        db.execute(
            "INSERT OR REPLACE INTO reviews(customer,product,score,body,status) VALUES(?,?,?,?,'Pending')",
            (uid, pid, number(data, "score", 1, 5), field(data, "body", 800)),
        )
    elif action == "wish":
        if not db.execute(
            "DELETE FROM wishes WHERE customer=? AND product=?", (uid, pid)
        ).rowcount:
            db.execute("INSERT INTO wishes VALUES(?,?)", (uid, pid))
    elif action == "watch":
        vid = field(data, "variant")
        check(
            db.execute(
                "SELECT 1 FROM variants WHERE id=? AND product_id=? AND active=1",
                (vid, pid),
            ).fetchone()
        )
        if not db.execute(
            "DELETE FROM watches WHERE customer=? AND variant=?", (uid, vid)
        ).rowcount:
            db.execute("INSERT INTO watches VALUES(?,?)", (uid, vid))
    else:
        check(False)
    return {"ok": True}


def credit_balance(db, uid):
    return db.execute(
        "SELECT coalesce(sum(amount),0) FROM spend_credits WHERE customer=?", (uid,)
    ).fetchone()[0]


def release_credit(db, oid):
    db.execute(
        """INSERT INTO spend_credits(customer,amount,reason,oid)
        SELECT customer,-amount,'Reinstated',oid FROM spend_credits c WHERE oid=? AND amount<0
        AND NOT EXISTS(SELECT 1 FROM spend_credits r WHERE r.oid=c.oid AND r.reason='Reinstated')""",
        (oid,),
    )


def voucher(db, user, data):
    uid = account(user)
    digest = token_verifier(field(data, "code", 64))
    rec = db.execute(
        "SELECT * FROM gift_codes WHERE digest=? AND email=? AND used=0",
        (digest, user["email"]),
    ).fetchone()
    check(rec, "Check the code and the recipient account.", 409)
    check(
        db.execute(
            "UPDATE gift_codes SET used=1 WHERE digest=? AND used=0", (digest,)
        ).rowcount,
        "Already claimed.",
        409,
    )
    db.execute(
        "INSERT INTO spend_credits(customer,amount,reason) VALUES(?,?,'Gift voucher')",
        (uid, rec["amount"]),
    )
    return {"ok": True}
