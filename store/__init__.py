"""Apply append-only migrations in the caller's startup transaction."""

from . import accounts, finance, mail, market, marketing, parcels, payments, tax, team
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
    check(user and user["role"] == "admin", "Administrator required.", 403)
    name = route.removeprefix("/api/operations/")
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
