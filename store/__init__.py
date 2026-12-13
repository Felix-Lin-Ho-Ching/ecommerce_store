"""Apply append-only migrations in the caller's startup transaction."""

from . import accounts, finance, mail, marketing, ops, parcels, payments, tax, team
from .common import Invalid as Invalid
from .common import check

MODULES = (mail, accounts, team, parcels, tax, payments, finance, marketing, ops)
ADMIN = {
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
    if version > len(MODULES):
        raise RuntimeError("Database requires a newer storefront")
    for index, module in enumerate(MODULES, 1):
        if index > version:
            for statement in module.SCHEMA.split(";"):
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
    target = (
        module.change(db, user, demo, data, provider)
        if module is payments
        else module.change(db, user, demo, data)
    )
    db.execute(
        "INSERT INTO admin_audit(actor,action,target) VALUES (?,?,?)",
        (user["email"], name + " " + str(data.get("action", "save"))[:40], str(target)),
    )
    return {"ok": True}
