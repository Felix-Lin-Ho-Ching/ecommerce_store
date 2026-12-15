"""Dated sales and credit documents. Costs are captured once, at checkout."""

import csv
import io
import json
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import market
from .common import check, field, number, rows

SCHEMA = """
CREATE TABLE costs(variant TEXT PRIMARY KEY,cents INTEGER NOT NULL);
CREATE TABLE sale_costs(order_id TEXT,variant TEXT,cents INTEGER,PRIMARY KEY(order_id,variant));
CREATE INDEX document_date ON documents(created)
"""


def snapshot(db, oid, lines):
    db.executemany(
        """INSERT INTO sale_costs SELECT ?,?,cents FROM costs WHERE variant=?""",
        ((oid, item["variant"], item["variant"]) for item in lines),
    )


def change(db, user, demo, data):
    variant = field(data, "variant")
    check(
        db.execute("SELECT 1 FROM variants WHERE id=?", (variant,)).fetchone(),
        "Unknown variant.",
    )
    db.execute(
        "INSERT OR REPLACE INTO costs VALUES(?,?)",
        (variant, number(data, "cents", 0, 100000000)),
    )
    return variant


def period(query, zone=UTC):
    today = datetime.now(zone).date()
    kind = query.get("period", ["monthly"])[0]
    end = today
    if kind == "custom":
        start = date.fromisoformat(query.get("start", [""])[0])
        end = date.fromisoformat(query.get("end", [""])[0])
    elif kind == "daily":
        start = today
    elif kind == "weekly":
        start = today - timedelta(days=today.weekday())
    else:
        check(kind == "monthly")
        start = today.replace(day=1)
    check(start <= end, "Choose a valid date range.")
    return str(start), str(end), kind


def dashboard(db, user, demo, query):
    code = market.currency(db)
    tz = market.profile(db)["timezone"] if code == "USD" else "UTC"
    zone = ZoneInfo(tz)
    start, end, kind = period(query, zone)

    bounds = utc_bounds(start, end, zone)
    return report(db, code, tz, start, end, kind, bounds)


def utc_bounds(start, end, zone):
    def midnight(value):
        return datetime.fromisoformat(value).replace(tzinfo=zone)

    try:
        bounds = tuple(
            t.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
            for t in (midnight(start), midnight(end) + timedelta(days=1))
        )
    except OverflowError:
        raise ValueError("Date range out of bounds") from None
    return bounds


def report(db, code, tz, start, end, kind, bounds):
    sales: dict = {}
    gross = discounts = tax = refunds = captured = shipping = cost = 0
    missing = False
    for doc in db.execute(
        "SELECT * FROM documents WHERE created>=? AND created<?", bounds
    ):
        if doc["kind"] == "CN":
            refunds += doc["amount"]
            tax -= doc["tax"]
            continue
        data = json.loads(doc["snapshot"])
        discounts += data["discount"]
        shipping += data["shipping"]
        gross += data["subtotal"]
        captured += doc["amount"]
        tax += doc["tax"]
        costs = dict(
            db.execute(
                "SELECT variant,cents FROM sale_costs WHERE order_id=?",
                (doc["order_id"],),
            )
        )
        for item in json.loads(data["items"]):
            variant = item.get("variant")
            entry = sales.setdefault(
                variant,
                {
                    "name": item["name"],
                    "sku": item.get("sku", ""),
                    "qty": 0,
                    "gross": 0,
                },
            )
            entry["qty"] += item["qty"]
            entry["gross"] += item["qty"] * item["price"]
            missing |= variant not in costs
            cost += costs.get(variant, 0) * item["qty"]
    for row in db.execute(
        """SELECT change,cents FROM stock_history h LEFT JOIN sale_costs c
        ON h.variant_id=c.variant AND h.reason IN ('Restock '||c.order_id,'Partial return '||c.order_id)
        WHERE h.created>=? AND h.created<? AND (reason LIKE 'Partial return FF-%' OR reason LIKE 'Restock FF-%')
        AND EXISTS (SELECT 1 FROM documents WHERE kind='INV' AND h.reason IN ('Restock '||order_id,'Partial return '||order_id))""",
        bounds,
    ):
        missing |= row["cents"] is None
        cost -= row["change"] * (row["cents"] or 0)
    net = captured - refunds - tax
    totals = {
        "Gross goods at list prices": gross,
        "Discounts": discounts,
        "Delivery charged": shipping,
        "Captured": captured,
        "Refunds": refunds,
        "Tax after credits": tax,
        "Net revenue ex tax": net,
        "Estimated goods cost": None if missing else cost,
        "Estimated gross profit": None if missing else net - cost,
    }
    inventory = rows(
        db,
        """SELECT v.id,v.sku,p.name,v.stock,c.cents,c.cents*v.stock AS valuation FROM variants v
       JOIN products p ON v.product_id=p.id LEFT JOIN costs c ON c.variant=v.id ORDER BY v.sku""",
    )
    reconciliation = rows(
        db,
        """SELECT DISTINCT d.order_id,o.payment,o.total,r.captured,r.refunded,r.fee,r.net,r.status,r.checked
        FROM documents d JOIN orders o ON o.id=d.order_id LEFT JOIN reconciliation r ON d.order_id=r.order_id WHERE d.created>=? AND d.created<?""",
        bounds,
    )
    return {
        "currency": code,
        "timezone": tz,
        "start": start,
        "end": end,
        "period": kind,
        "totals": totals,
        "sales": list(sales.values()),
        "inventory": inventory,
        "reconciliation": reconciliation,
    }


def export(report):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "From " + report["timezone"],
            "Through " + report["timezone"],
            "Amounts in " + report["currency"] + " cents",
        ]
    )
    writer.writerow([report["start"], report["end"]])
    writer.writerows(report["totals"].items())
    for key in ("sales", "inventory", "reconciliation"):
        records = report[key]
        if not records:
            continue
        writer.writerow([key])
        writer.writerow(records[0].keys())
        for row in records:
            writer.writerow(
                [
                    "'" + val
                    if isinstance(val, str)
                    and val.lstrip().startswith(("=", "+", "-", "@"))
                    else val
                    for val in row.values()
                ]
            )
    return buf.getvalue().encode("utf-8-sig")
