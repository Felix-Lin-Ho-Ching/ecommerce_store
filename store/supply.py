"""Physical stock by location and lot, timed releases, purchase receipts and kits."""

import csv
import io
import re
import secrets
import time
from datetime import UTC, date, datetime

from . import parcels
from .common import check, field, number, rows


def day(data, key="due"):
    value = field(data, key, 10)
    check(
        date.fromisoformat(value) >= datetime.now(UTC).date(),
        "Choose today or a later date.",
    )
    return value


def variant(db, data, key="variant"):
    identifier = field(data, key, 100)
    v = db.execute("SELECT * FROM variants WHERE id=?", (identifier,)).fetchone()
    check(v, "Choose a valid option.")
    return v


def change_stock(db, vid, delta, reason, oid=None):
    row = db.execute("SELECT stock FROM variants WHERE id=?", (vid,)).fetchone()
    check(row and row[0] + delta >= 0, "Insufficient stock.", 409)
    if delta < 0:
        bins = rows(
            db,
            "SELECT * FROM bins WHERE variant=? AND qty>0 ORDER BY warehouse,lot",
            (vid,),
        )
        free = row[0] - sum(b["qty"] for b in bins)
        check(free >= 0, "Reconcile inventory counts first.", 409)
        left = -delta
        for b in [{"warehouse": 1, "lot": "", "qty": free}, *bins]:
            take = min(left, b["qty"])
            if not take:
                continue
            wh, lot = b["warehouse"], b["lot"]
            if lot:
                db.execute(
                    "UPDATE bins SET qty=qty-? WHERE variant=? AND warehouse=? AND lot=?",
                    (take, vid, wh, lot),
                )
            if oid:
                db.execute(
                    """INSERT INTO picks VALUES(?,?,?,?,?) ON CONFLICT(oid,variant,warehouse,lot)
                    DO UPDATE SET qty=qty+excluded.qty""",
                    (oid, vid, wh, lot, take),
                )
            left -= take
            if not left:
                break
    db.execute("UPDATE variants SET stock=stock+? WHERE id=?", (delta, vid))
    if delta:
        db.execute(
            "INSERT INTO stock_history(variant_id,change,reason) VALUES(?,?,?)",
            (vid, delta, reason),
        )


def reserve(db, oid, line):
    vid, qty = line["variant"], line["qty"]
    stock = db.execute("SELECT stock FROM variants WHERE id=?", (vid,)).fetchone()
    check(stock, "Option no longer available.", 409)
    delayed = max(0, qty - stock[0])
    if delayed:
        check(
            line.get("incoming")
            and db.execute(
                """UPDATE incoming SET units=units-?
            WHERE variant=? AND units>=? AND due=? AND kind=?""",
                (
                    delayed,
                    vid,
                    delayed,
                    line["incoming"]["due"],
                    line["incoming"]["kind"],
                ),
            ).rowcount,
            "Stock changed or there are insufficient units. Refresh and try again.",
            409,
        )
        db.execute(
            "INSERT INTO owed(oid,variant,qty,revision) SELECT ?,variant,?,revision FROM incoming WHERE variant=?",
            (oid, delayed, vid),
        )
    change_stock(db, vid, -(qty - delayed), "Order " + oid, oid)


def release(db, oid, vid, qty):
    r = db.execute(
        "SELECT qty,revision FROM owed WHERE oid=? AND variant=?", (oid, vid)
    ).fetchone()
    if r:
        check(qty >= r[0], "Reconcile outstanding quantities first.", 409)
        qty -= r[0]
        db.execute("DELETE FROM owed WHERE oid=? AND variant=?", (oid, vid))
        # Closing or replacing the offer must survive cancellation of older orders.
        db.execute(
            "UPDATE incoming SET units=units+? WHERE variant=? AND revision=?",
            (r[0], vid, r[1]),
        )
    change_stock(db, vid, qty, "Restock " + oid)


def publish(db, now):
    for job in rows(db, "SELECT * FROM releases WHERE due<=?", (now,)):
        pid = job["product"]
        check_target = db.execute(
            """SELECT 1 FROM products p WHERE id=? AND image<>'' AND
            EXISTS(SELECT 1 FROM variants WHERE product_id=p.id AND active=1)""",
            (pid,),
        ).fetchone()
        if check_target:
            db.execute("UPDATE products SET active=1 WHERE id=?", (pid,))
            db.execute(
                "INSERT INTO admin_audit(actor,action,target) VALUES(?,'Scheduled product release',?)",
                (job["actor"], pid),
            )
        db.execute("DELETE FROM releases WHERE product=?", (pid,))


def listings(db, demo):
    products = rows(
        db,
        """SELECT p.id,p.name,p.category,p.series,p.description,p.feature,p.image,p.active,r.due,
      f.source,f.rights,f.safety FROM products p LEFT JOIN releases r ON p.id=r.product
      LEFT JOIN product_files f ON p.id=f.product ORDER BY p.rowid DESC""",
    )
    variants = rows(
        db,
        """SELECT v.*,p.name,c.cents AS cost,m.barcode,m.was,m.size,m.colour,m.photo,m.threshold,
      i.units,i.due,i.kind FROM variants v JOIN products p ON p.id=v.product_id
      LEFT JOIN costs c ON c.variant=v.id LEFT JOIN merchandising m ON m.variant=v.id
      LEFT JOIN incoming i ON i.variant=v.id ORDER BY v.sku""",
    )
    for v in variants:
        v["approved"] = parcels.approved([v], demo)
    return {
        "products": products,
        "variants": variants,
        "gallery": rows(db, "SELECT id,product_id,label FROM gallery"),
    }


def duplicate(db, pid, demo):
    new = ("toy-" if demo else "item-") + secrets.token_hex(10)
    item = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    check(item, "Unknown item.")
    url = (
        item["image"].replace("/" + pid + "/", "/" + new + "/") if item["photo"] else ""
    )
    db.execute(
        """INSERT INTO products SELECT ?,substr(name,1,151)||' (copy)',category,series,price,?,description,
        feature,0,photo FROM products WHERE id=?""",
        (new, url, pid),
    )
    for v in rows(db, "SELECT * FROM variants WHERE product_id=?", (pid,)):
        key = new if v["id"] == pid else "variant-" + secrets.token_hex(10)
        db.execute(
            "INSERT INTO variants VALUES(?,?,?,?,?,0,?)",
            (key, new, v["label"], "FF-" + key.upper(), v["price"], v["active"]),
        )
    for r in db.execute("SELECT label,photo FROM gallery WHERE product_id=?", (pid,)):
        db.execute(
            "INSERT INTO gallery VALUES(?,?,?,?)", (secrets.token_hex(16), new, *r)
        )
    return new


def import_csv(db, data, demo):
    reader = csv.DictReader(io.StringIO(field(data, "csv", 220000).lstrip("\ufeff")))
    required = {
        "sku",
        "name",
        "category",
        "series",
        "description",
        "feature",
        "price_cents",
    }
    check(
        reader.fieldnames and required.issubset(reader.fieldnames),
        "Check the CSV column names.",
    )
    seen: set[str] = set()
    for r in reader:
        sku = field(r, "sku", 80).upper()
        check(
            re.fullmatch(r"[A-Z0-9][A-Z0-9_. -]*", sku)
            and sku not in seen
            and len(seen) < 500,
            "Use up to 500 unique SKUs.",
        )
        seen.add(sku)
        category = field(r, "category", 60)
        check(category.casefold() != "all" and category.isprintable())
        price = number(r, "price_cents", 1, 999999)
        values = (
            field(r, "name"),
            category,
            field(r, "series", 40),
            price,
            field(r, "description", 2000),
            field(r, "feature", 100),
        )
        found = db.execute("SELECT * FROM variants WHERE sku=?", (sku,)).fetchone()
        if found:
            check(
                found["id"] == found["product_id"],
                "Import only the main listing SKU for each product.",
            )
            db.execute(
                "UPDATE products SET name=?,category=?,series=?,price=?,description=?,feature=? WHERE id=?",
                (*values, found["id"]),
            )
            db.execute("UPDATE variants SET price=? WHERE id=?", (price, found["id"]))
        else:
            key = ("toy-" if demo else "item-") + secrets.token_hex(10)
            db.execute(
                "INSERT INTO products(id,name,category,series,price,image,description,feature,active) VALUES(?,?,?,?,?,'',?,?,0)",
                (key, *values),
            )
            db.execute(
                "INSERT INTO variants VALUES(?,?,'Standard',?,?,0,1)",
                (key, key, sku, price),
            )
    check(seen, "The file contains no products.")
    return len(seen)


def studio(db, user, demo, data):
    action = field(data, "action")
    if action == "import":
        return import_csv(db, data, demo)
    if action == "style":
        v = variant(db, data)
        price = number(data, "was", 0, 999999)
        check(
            not price or price > v["price"],
            "Regular price must exceed the selling price.",
        )
        photo = field(data, "photo", 100, True)
        if photo:
            check(
                db.execute(
                    "SELECT 1 FROM gallery WHERE product_id=? AND id=?",
                    (v["product_id"], photo),
                ).fetchone(),
                "Choose a photo from this item.",
            )
            photo = "/gallery-photos/" + photo + ".webp"
        barcode = field(data, "barcode", 80, True)
        check(
            not barcode
            or not db.execute(
                "SELECT 1 FROM merchandising WHERE barcode=? AND variant<>?",
                (barcode, v["id"]),
            ).fetchone(),
            "Barcode already in use.",
        )
        db.execute(
            "INSERT OR REPLACE INTO merchandising VALUES(?,?,?,?,?,?,?)",
            (
                v["id"],
                price,
                field(data, "colour", 50, True),
                field(data, "size", 50, True),
                photo,
                barcode,
                number(data, "threshold", 0, 100000),
            ),
        )
        return v["id"]
    pid = field(data, "product")
    item = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    check(item, "Product unavailable.")
    if action == "duplicate":
        return duplicate(db, pid, demo)
    if action == "evidence":
        db.execute(
            "INSERT OR REPLACE INTO product_files VALUES(?,?,?,?)",
            (
                pid,
                field(data, "source", 300),
                field(data, "rights", 400),
                field(data, "safety", 500, True),
            ),
        )
    else:
        check(action in ("draft", "schedule", "list"))
        if action != "draft":
            check(
                item["image"]
                and db.execute(
                    "SELECT 1 FROM variants WHERE product_id=? AND active=1", (pid,)
                ).fetchone(),
                "Add a photo and an active option first.",
            )
        db.execute("DELETE FROM releases WHERE product=?", (pid,))
        db.execute("UPDATE products SET active=? WHERE id=?", (action == "list", pid))
        if action == "schedule":
            due = int(
                datetime.fromisoformat(field(data, "due", 20))
                .replace(tzinfo=UTC)
                .timestamp()
            )
            check(
                time.time() < due < time.time() + 366 * 86400,
                "Choose a future UTC time within a year.",
            )
            db.execute("INSERT INTO releases VALUES(?,?,?)", (pid, due, user["email"]))
    return pid


def dashboard(db, demo):
    return {
        "variants": listings(db, demo)["variants"],
        "suppliers": rows(db, "SELECT * FROM suppliers"),
        "warehouses": rows(db, "SELECT * FROM warehouses"),
        "bins": rows(db, "SELECT * FROM bins WHERE qty>0"),
        "purchases": rows(db, "SELECT * FROM receipts ORDER BY id DESC"),
        "owed": rows(db, "SELECT * FROM owed"),
        "kits": rows(db, "SELECT * FROM kits"),
        "picks": rows(db, "SELECT * FROM picks ORDER BY rowid DESC LIMIT 500"),
    }


def change(db, data):
    action = field(data, "action")
    if action == "supplier":
        r = db.execute(
            "INSERT OR IGNORE INTO suppliers(name,contact) VALUES(?,?)",
            (field(data, "name"), field(data, "contact")),
        )
        check(r.rowcount, "Supplier already exists.")
        return r.lastrowid
    if action == "warehouse":
        r = db.execute(
            "INSERT OR IGNORE INTO warehouses(name) VALUES(?)", (field(data, "name"),)
        )
        check(r.rowcount, "Warehouse already exists.")
        return r.lastrowid
    if action == "receive":
        rid = number(data, "id")
        po = db.execute(
            "SELECT * FROM receipts WHERE id=? AND state='Open'", (rid,)
        ).fetchone()
        check(po, "Purchase already closed.", 409)
        db.execute("UPDATE receipts SET state='Received' WHERE id=?", (rid,))
        vid, wh, qty = po["variant"], po["warehouse"], po["qty"]
        lot = field(data, "lot", 100)
        db.execute(
            "INSERT INTO bins VALUES(?,?,?,?) ON CONFLICT(variant,warehouse,lot) DO UPDATE SET qty=qty+excluded.qty",
            (vid, wh, lot, qty),
        )
        change_stock(db, vid, qty, "Purchase " + str(rid))
        db.execute("INSERT OR REPLACE INTO costs VALUES(?,?)", (vid, po["cost"]))
        for hold in rows(
            db, "SELECT * FROM owed WHERE variant=? ORDER BY rowid", (vid,)
        ):
            if not qty:
                break
            allocated = min(qty, hold["qty"])
            change_stock(db, vid, -allocated, "Allocate " + hold["oid"], hold["oid"])
            if allocated == hold["qty"]:
                db.execute(
                    "DELETE FROM owed WHERE variant=? AND oid=?", (vid, hold["oid"])
                )
            else:
                db.execute(
                    "UPDATE owed SET qty=qty-? WHERE variant=? AND oid=?",
                    (allocated, vid, hold["oid"]),
                )
            qty -= allocated
        # Reserved units already reduced the incoming offer at checkout. Only
        # the unallocated balance now moves from the offer to on-hand stock.
        if qty:
            db.execute(
                "UPDATE incoming SET units=max(units-?,0) WHERE variant=?", (qty, vid)
            )
        return rid
    v = variant(db, data)
    vid = v["id"]
    if action == "incoming":
        kind = field(data, "kind")
        check(kind in ("Preorder", "Backorder"))
        db.execute(
            """INSERT INTO incoming(variant,kind,due,units) VALUES(?,?,?,?)
            ON CONFLICT(variant) DO UPDATE SET kind=excluded.kind,due=excluded.due,
              units=excluded.units,revision=incoming.revision+1""",
            (vid, kind, day(data), number(data, "units", 0, 10000)),
        )
        return vid
    qty = number(data, "qty", 1, 100000)
    if action in ("purchase", "transfer"):
        wh = number(data, "warehouse")
        check(db.execute("SELECT 1 FROM warehouses WHERE id=?", (wh,)).fetchone())
        if action == "purchase":
            sid = number(data, "supplier")
            check(db.execute("SELECT 1 FROM suppliers WHERE id=?", (sid,)).fetchone())
            return db.execute(
                """INSERT INTO receipts(supplier,warehouse,variant,qty,cost,state)
                VALUES(?,?,?,?,?,'Open')""",
                (sid, wh, vid, qty, number(data, "cost", 0, 10000000)),
            ).lastrowid
        lot = field(data, "lot", 100)
        source = number(data, "source", 0)
        if source:
            check(
                db.execute(
                    "UPDATE bins SET qty=qty-? WHERE variant=? AND warehouse=? AND lot=? AND qty>=?",
                    (qty, vid, source, lot, qty),
                ).rowcount,
                "Insufficient units in lot.",
            )
        else:
            used = db.execute(
                "SELECT coalesce(sum(qty),0) FROM bins WHERE variant=?", (vid,)
            ).fetchone()[0]
            check(v["stock"] - used >= qty, "Insufficient unassigned stock.")
        db.execute(
            "INSERT INTO bins VALUES(?,?,?,?) ON CONFLICT(variant,warehouse,lot) DO UPDATE SET qty=qty+excluded.qty",
            (vid, wh, lot, qty),
        )
    elif action == "component":
        part = variant(db, data, "part")["id"]
        check(
            part != vid
            and not db.execute(
                "SELECT 1 FROM kits WHERE part=? OR parent=?", (vid, part)
            ).fetchone(),
            "Kits cannot contain kits.",
        )
        db.execute("INSERT OR REPLACE INTO kits VALUES(?,?,?)", (vid, part, qty))
    elif action == "assemble":
        parts = rows(db, "SELECT * FROM kits WHERE parent=?", (vid,))
        check(parts, "Add components first.")
        for part in parts:
            change_stock(db, part["part"], -qty * part["qty"], "Assembly " + v["sku"])
        change_stock(db, vid, qty, "Assembled kits")
    else:
        check(False)
    return vid
