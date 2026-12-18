"""Staff records extend existing dispatcher and driver accounts."""

import os

from .accounts import issue
from .common import address, check, field, number, rows

SCHEMA = """
CREATE TABLE employees(user_id INTEGER PRIMARY KEY, department TEXT, responsibility TEXT, active INTEGER DEFAULT 1);
CREATE TABLE tasks(id INTEGER PRIMARY KEY, assignee INTEGER, description TEXT, assigned TEXT DEFAULT CURRENT_TIMESTAMP, completed TEXT);
CREATE TABLE bootstrap(user_id INTEGER PRIMARY KEY, salt TEXT, fingerprint TEXT)
"""
SIGNINS = "CREATE TABLE staff_signins(id INTEGER PRIMARY KEY,actor TEXT,user_id INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP);"
ACTIVE = "hash IS NOT NULL AND NOT EXISTS(SELECT 1 FROM employees WHERE user_id=users.id AND active=0)"


def primary_admin(demo):
    if demo:
        return "dispatch@foamfield.test"
    return os.getenv("ADMIN_EMAIL", "dispatch@foamfield.test").lower()


def dashboard(db, user, demo, query):
    staff = rows(
        db,
        """SELECT u.id,email,role,department,responsibility,coalesce(active,1) AS active,hash IS NOT NULL AS ready,
    EXISTS(SELECT 1 FROM bootstrap WHERE user_id=u.id) AS managed,
    (SELECT count(*) FROM tasks WHERE assignee=u.id) AS assigned,
    (SELECT count(*) FROM tasks WHERE assignee=u.id AND completed IS NOT NULL) AS completed,
    (SELECT count(*) FROM admin_audit WHERE actor=u.email AND action='Order deliver') AS deliveries
    FROM users u LEFT JOIN employees ON u.id=user_id WHERE role IN ('admin','driver','staff') ORDER BY email""",
    )
    for person in staff:
        person["primary"] = person["role"] == "admin" and person[
            "email"
        ] == primary_admin(demo)
    return {
        "staff": staff,
        "self": user["id"],
        "tasks": rows(
            db,
            "SELECT tasks.*,email FROM tasks JOIN users ON users.id=assignee ORDER BY completed IS NULL DESC,tasks.id DESC",
        ),
        "activity": rows(
            db,
            """SELECT actor,action,target,created FROM admin_audit
        UNION ALL SELECT actor,'Staff sign in',user_id,created FROM staff_signins ORDER BY created DESC LIMIT 150""",
        ),
    }


def change(db, user, demo, data):
    action = field(data, "action")
    if action in ("invite", "edit"):
        role = field(data, "role")
        check(role in ("admin", "driver", "staff"))
        department = field(data, "department")
        responsibility = field(data, "responsibility", 400)
    if action == "invite":
        email = address(data, demo)
        result = db.execute(
            "INSERT OR IGNORE INTO users(email,role) VALUES(?,?)", (email, role)
        )
        check(result.rowcount, "Address already in use.", 409)
        uid = result.lastrowid
        db.execute(
            "INSERT INTO employees VALUES(?,?,?,1)", (uid, department, responsibility)
        )
        issue(db, email, "invite")
        return uid
    uid = number(data, "id")
    person = db.execute(
        """SELECT users.*,coalesce(active,1) enabled FROM users LEFT JOIN employees ON user_id=users.id
                WHERE users.id=? AND role IN ('driver','admin','staff')""",
        (uid,),
    ).fetchone()
    check(person, "Employee unavailable.", 404)
    if action == "assign":
        check(person["enabled"] and person["hash"], "Activate the employee first.")
        return db.execute(
            "INSERT INTO tasks(assignee,description) VALUES(?,?)",
            (uid, field(data, "description", 500)),
        ).lastrowid
    if action == "resend":
        check(person["enabled"] and not person["hash"], "Invitation not available.")
        issue(db, person["email"], "invite")
        return uid
    check(action in ("edit", "enable", "disable"))
    if person["role"] == "admin" and person["email"] == primary_admin(demo):
        check(
            action == "enable" or (action == "edit" and role == "admin"),
            "The primary administrator must retain store access.",
            409,
        )
    db.execute("INSERT OR IGNORE INTO employees(user_id) VALUES(?)", (uid,))
    if action == "edit":
        db.execute(
            "UPDATE employees SET department=?,responsibility=? WHERE user_id=?",
            (department, responsibility, uid),
        )
        if person["role"] == role:
            return uid
        check(
            not db.execute(
                "SELECT 1 FROM bootstrap WHERE user_id=?", (uid,)
            ).fetchone(),
            "This role is configured by the operator.",
        )
        db.execute("DELETE FROM permission_sets WHERE staff=?", (uid,))
        db.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
    else:
        db.execute(
            "UPDATE employees SET active=? WHERE user_id=?", (action == "enable", uid)
        )
    check(uid != user["id"], "You cannot revoke your own permissions.", 409)
    check(
        not db.execute(
            "SELECT 1 FROM orders WHERE assigned=? AND state IN ('assigned','out for delivery')",
            (uid,),
        ).fetchone(),
        "Reassign or complete open deliveries first.",
        409,
    )
    db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    db.execute("DELETE FROM challenges WHERE email=?", (person["email"],))
    return uid


def tasks(db, user, data=None):
    check(user and user["role"] in ("driver", "admin", "staff"), "Staff only.", 403)
    if data is not None:
        tid = number(data, "id")
        check(
            db.execute(
                "UPDATE tasks SET completed=CURRENT_TIMESTAMP WHERE assignee=? AND id=? AND completed IS NULL",
                (user["id"], tid),
            ).rowcount,
            "Task unavailable.",
            404,
        )
        db.execute(
            "INSERT INTO admin_audit(actor,action,target) VALUES(?,'Task completed',?)",
            (user["email"], tid),
        )
    return {
        "tasks": rows(
            db,
            "SELECT * FROM tasks WHERE assignee=? AND completed IS NULL",
            (user["id"],),
        )
    }
