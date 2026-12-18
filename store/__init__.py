"""Apply append-only migrations in the caller's startup transaction."""

from . import (
    accounts,
    desk,
    eligibility,
    finance,
    gallery,
    mail,
    market,
    marketing,
    parcels,
    payments,
    retail,
    tax,
    team,
    workspace,
)
from . import jobs as jobs
from . import supply as supply
from .common import Invalid as Invalid
from .common import check

MAINTENANCE_SCHEMA = """CREATE TABLE maintenance(id INTEGER PRIMARY KEY CHECK(id=1),backup TEXT,failed INTEGER DEFAULT 0);
INSERT INTO maintenance(id) VALUES(1);
CREATE TABLE recovered_customers(user_id INTEGER PRIMARY KEY)"""
MIGRATIONS = (
    mail.SCHEMA,
    accounts.SCHEMA,
    team.SCHEMA,
    parcels.SCHEMA,
    tax.SCHEMA,
    payments.SCHEMA,
    finance.SCHEMA,
    marketing.SCHEMA,
    MAINTENANCE_SCHEMA,
    team.SIGNINS,
    market.SCHEMA,
    payments.RECOVERY_SCHEMA,
    retail.SCHEMA + ";" + desk.SCHEMA,
    """
    ALTER TABLE cases ADD COLUMN customer_id INTEGER;
    CREATE INDEX cases_customer ON cases(customer_id);
    CREATE INDEX cases_order ON cases(oid);
    CREATE INDEX cases_updated ON cases(updated DESC,id DESC);
    CREATE INDEX messages_ticket ON messages(ticket,id);
    ALTER TABLE incoming ADD COLUMN revision INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE owed ADD COLUMN revision INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE baskets ADD COLUMN line_id TEXT NOT NULL DEFAULT '';
    UPDATE baskets SET line_id=hex(randomblob(16));
    CREATE TABLE basket_reviews(review TEXT PRIMARY KEY,owner TEXT NOT NULL,digest TEXT NOT NULL,created INTEGER NOT NULL);
    CREATE INDEX review_age ON basket_reviews(created)
    """,
    gallery.SCHEMA,
    eligibility.SCHEMA,
    """
    CREATE TABLE acceptance(oid TEXT PRIMARY KEY,terms TEXT NOT NULL,age INTEGER,acknowledged TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE service_options(zone_id INTEGER PRIMARY KEY,ground INTEGER NOT NULL,adult INTEGER NOT NULL);
    CREATE TABLE gateway_attempts(ref TEXT PRIMARY KEY,oid TEXT NOT NULL,kind TEXT NOT NULL,
       amount INTEGER NOT NULL,refund_key TEXT UNIQUE,remote TEXT,status TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX gateway_order ON gateway_attempts(oid);
    CREATE TABLE dispute_cases(reference TEXT PRIMARY KEY,oid TEXT NOT NULL,due TEXT,notes TEXT,updated TEXT DEFAULT CURRENT_TIMESTAMP)
    """,
)
ADMIN = {
    "market": market,
    "marketing": marketing,
    "finance": finance,
    "payments": payments,
    "tax": tax,
    "parcels": parcels,
    "team": team,
    "mail": mail,
}


def migrate(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS store_migrations(version INTEGER PRIMARY KEY, applied TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    version = db.execute(
        "SELECT coalesce(max(version),0) FROM store_migrations"
    ).fetchone()[0]
    if version > len(MIGRATIONS):
        raise RuntimeError("Database requires a newer storefront")
    for index, schema in enumerate(MIGRATIONS, 1):
        if index > version:
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute("INSERT INTO store_migrations(version) VALUES(?)", (index,))


def admin(db, user, demo, route, query, data=None, provider=None):
    name = route.removeprefix("/api/operations/")
    if name in workspace.MODULES:
        check(name in workspace.permissions(db, user), "Permission required.", 403)
        if data is None:
            return workspace.dashboard(db, user, demo, name, query)
        target = workspace.change(db, user, demo, name, data)
        db.execute(
            "INSERT INTO admin_audit(actor,action,target) VALUES(?,?,?)",
            (user["email"], name + " " + str(data.get("action", ""))[:32], str(target)),
        )
        return {"ok": True}
    check(user and user["role"] == "admin", "Administrator required.", 403)
    check(name in ADMIN, "Page not found.", 404)
    module = ADMIN[name]
    if data is None:
        return module.dashboard(db, user, demo, query)
    from .common import field

    action = field(data, "action", 32, optional=True) or "save"
    target = (
        module.change(db, user, demo, data, provider)
        if module is payments
        else module.change(db, user, demo, data)
    )
    db.execute(
        "INSERT INTO admin_audit(actor,action,target) VALUES (?,?,?)",
        (user["email"], name + " " + action, str(target)),
    )
    return {"ok": True}
