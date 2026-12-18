"""Market-specific rates, integer minor units and immutable invoice snapshots."""

import io
import json
import os
import textwrap
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import reportlab
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from . import market
from .common import check, field, number, rows

SCHEMA = """
CREATE TABLE tax_rules(id INTEGER PRIMARY KEY,name TEXT,low INTEGER,high INTEGER,bps INTEGER,mode TEXT,delivery INTEGER);
CREATE TABLE order_tax(order_id TEXT PRIMARY KEY,name TEXT,bps INTEGER,mode TEXT,goods INTEGER,shipping INTEGER);
CREATE TABLE documents(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, kind TEXT, amount INTEGER,tax INTEGER, snapshot TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE UNIQUE INDEX single_invoice ON documents(order_id) WHERE kind='INV'
"""
for face, filename in (("Regular", "Vera.ttf"), ("Bold", "VeraBd.ttf")):
    pdfmetrics.registerFont(
        TTFont(face, str(Path(reportlab.__file__).parent / "fonts" / filename))
    )


def dashboard(db, user, demo, query):
    us = market.currency(db) == "USD"
    zone = market.profile(db)["timezone"] if us else "UTC"
    tz = ZoneInfo(zone)

    def local_stamp(stamp):
        return (
            datetime.fromisoformat(stamp)
            .replace(tzinfo=UTC)
            .astimezone(tz)
            .strftime("%Y-%m-%d %H:%M:%S")
        )

    db.create_function("store_time", 1, local_stamp)
    return {
        "timezone": zone,
        "byState": rows(
            db,
            """SELECT substr(store_time(d.created),1,4) AS year, m.state,
                sum(d.kind='INV') AS invoices,
                sum(CASE WHEN d.kind='INV' THEN d.amount-d.tax ELSE 0 END) AS sales,
                sum(CASE WHEN d.kind='CN' THEN d.amount-d.tax ELSE 0 END) AS credits,
                sum(CASE WHEN d.kind='INV' THEN d.tax ELSE -d.tax END) AS tax
            FROM documents d JOIN order_market m ON d.order_id=m.order_id
            WHERE m.currency='USD' GROUP BY year,m.state ORDER BY year DESC,m.state""",
        )
        if us
        else [],
        "rules": rows(db, "SELECT * FROM sales_rates ORDER BY state, low")
        if us
        else rows(db, "SELECT * FROM tax_rules ORDER BY low"),
        "totals": rows(
            db,
            """SELECT substr(store_time(created),1,7) month,coalesce(name,'Unconfigured') name,mode,bps,
       sum(CASE WHEN kind='INV' THEN amount ELSE -amount END) gross,
       sum(CASE WHEN kind='INV' THEN tax ELSE -tax END) tax FROM documents LEFT JOIN order_tax USING(order_id)
       GROUP BY month,name,mode,bps ORDER BY month DESC""",
        ),
        "documents": rows(
            db,
            "SELECT id,order_id,kind,amount,tax,store_time(created) created FROM documents ORDER BY id DESC",
        ),
    }


def change(db, user, demo, data):
    if market.currency(db) == "USD":
        return market.rate_change(db, data)
    if data.get("action") == "remove":
        key = number(data, "id")
        check(db.execute("DELETE FROM tax_rules WHERE id=?", (key,)).rowcount)
        return key
    low, high = number(data, "low", 0, 9999), number(data, "high", 0, 9999)
    mode = field(data, "mode")
    check(
        mode in ("inclusive", "exclusive") and low <= high,
        "Check mode and postcode range.",
    )
    check(
        not db.execute(
            "SELECT 1 FROM tax_rules WHERE high>=? AND low<=?", (low, high)
        ).fetchone(),
        "Ranges cannot overlap.",
        409,
    )
    return db.execute(
        "INSERT INTO tax_rules(name,low,high,bps,mode,delivery) VALUES(?,?,?,?,?,?)",
        (
            field(data, "name", 50),
            low,
            high,
            number(data, "bps", 0, 10000),
            mode,
            number(data, "delivery", 0, 1),
        ),
    ).lastrowid


def quote(db, postcode, net, delivery):
    rule = db.execute(
        "SELECT * FROM tax_rules WHERE ? BETWEEN low AND high", (int(postcode),)
    ).fetchone()
    if not rule:
        return {
            "name": "Unconfigured",
            "mode": "none",
            "bps": 0,
            "goods": 0,
            "shipping": 0,
        }
    bps = rule["bps"]
    divisor = 10000 + (bps if rule["mode"] == "inclusive" else 0)

    def part(value):
        return (value * bps + divisor // 2) // divisor

    return {
        "name": rule["name"],
        "mode": rule["mode"],
        "bps": bps,
        "goods": part(net),
        "shipping": part(delivery) if rule["delivery"] else 0,
    }


def breakdown(db, oid):
    data = db.execute("SELECT * FROM order_tax WHERE order_id=?", (oid,)).fetchone()
    return (
        dict(data)
        if data
        else {"name": "Legacy", "mode": "none", "bps": 0, "goods": 0, "shipping": 0}
    )


def document(db, oid, credit=None, reason=""):
    order = dict(db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone())
    info = breakdown(db, oid)
    discount = db.execute(
        "SELECT amount FROM order_discounts WHERE order_id=?", (oid,)
    ).fetchone()
    snapshot = {k: order[k] for k in ("name", "items", "subtotal", "shipping", "total")}
    sale = db.execute("SELECT * FROM order_market WHERE order_id=?", (oid,)).fetchone()
    snapshot.update(
        currency=sale["currency"] if sale else market.currency(db),
        seller=sale["seller"] if sale else os.getenv("INVOICE_ISSUER", "Demo store"),
        discount=discount[0] if discount else 0,
        rule=info,
        reason=reason,
    )
    tax = info["goods"] + info["shipping"]
    if credit is not None:
        invoice = db.execute(
            "SELECT id,snapshot FROM documents WHERE order_id=? AND kind='INV'", (oid,)
        ).fetchone()
        if invoice:
            snapshot.update(
                invoice=invoice[0], seller=json.loads(invoice["snapshot"])["seller"]
            )
        paid, prior = db.execute(
            "SELECT coalesce(sum(amount),0),coalesce(sum(tax),0) FROM documents WHERE order_id=? AND kind='CN'",
            (oid,),
        ).fetchone()
        check(paid + credit <= order["total"], "Refund exceeds total.", 409)
        goods = (
            order["subtotal"]
            - snapshot["discount"]
            + (info["goods"] if info["mode"] == "exclusive" else 0)
        )
        if paid + credit < order["total"]:
            tax = min(
                info["goods"],
                ((paid + credit) * info["goods"] + goods // 2) // max(goods, 1),
            )
        tax -= prior
    db.execute(
        "INSERT INTO documents(order_id,kind,amount,tax,snapshot) VALUES(?,?,?,?,?)",
        (
            oid,
            "INV" if credit is None else "CN",
            order["total"] if credit is None else credit,
            tax,
            json.dumps(snapshot),
        ),
    )


def download(db, user, key):
    doc = db.execute(
        """SELECT d.*,o.customer_id FROM documents d JOIN orders o ON o.id=d.order_id WHERE d.id=?""",
        (key,),
    ).fetchone()
    check(
        doc
        and user
        and (
            user["role"] == "admin"
            or (user["role"] == "customer" and user["id"] == doc["customer_id"])
        ),
        "Document unavailable.",
        404,
    )
    return render(doc)


def render(doc):
    data = json.loads(doc["snapshot"])
    rule = data["rule"]
    code = data.get("currency", "AUD")
    out = io.BytesIO()
    c = Canvas(out, pagesize=(595, 842))
    title = "Invoice" if doc["kind"] == "INV" else "Credit note"
    label = f"{doc['kind']}-{doc['id']:07d}"
    c.setTitle(label)

    def page():
        c.setFillColorRGB(0.09, 0.14, 0.24)
        c.rect(0, 718, 595, 124, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Bold", 26)
        c.drawString(42, 775, title)
        c.setFont("Regular", 12)
        c.drawString(42, 744, label)
        c.drawRightString(551, 775, doc["created"] + " UTC")
        c.drawRightString(551, 744, "Order " + doc["order_id"])
        c.setFillColorRGB(0.09, 0.14, 0.24)
        c.setFont("Regular", 9)
        c.drawRightString(551, 30, code + "    /    Page " + str(c.getPageNumber()))
        return 682

    y = page()

    def line(text, cents=None, bold=False):
        nonlocal y
        parts = textwrap.wrap(" ".join(text.split()), 56) or [""]
        for i, part in enumerate(parts):
            if y < 65:
                c.showPage()
                y = page()
            c.setFont("Bold" if bold else "Regular", 11)
            c.drawString(42, y, part)
            if not i and cents is not None:
                c.drawRightString(551, y, f"{cents / 100:,.2f}")
            y -= 20

    line(data["seller"], bold=True)
    line("Customer   " + data["name"])
    y -= 18
    if doc["kind"] == "INV":
        line("Description", bold=True)
        for item in json.loads(data["items"]):
            line(
                f"{item['qty']} x {item['name']} @ {item['price'] / 100:.2f}",
                item["price"] * item["qty"],
            )
        if data["discount"]:
            line("Discount", -data["discount"])
        line("Delivery", data["shipping"])
    else:
        if "invoice" in data:
            line(f"Against INV-{data['invoice']:07d}", bold=True)
        line(data["reason"] or "Refund")
    y -= 14
    percent = f"{rule['bps'] / 100:.4f}".rstrip("0").rstrip(".")
    line(f"{rule['name']} / {rule['mode']} / {percent}%")
    line("Tax component", doc["tax"])
    line(
        f"Total paid ({code})" if doc["kind"] == "INV" else f"Amount credited ({code})",
        doc["amount"],
        True,
    )
    c.save()
    return out.getvalue()
