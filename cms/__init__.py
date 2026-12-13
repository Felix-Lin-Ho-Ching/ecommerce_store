"""Versioned storefront data. The caller owns the transaction and session check."""

import io
import json
from pathlib import Path

from PIL import Image

from .content import (
    COLUMNS,
    FONTS,
    check,
    component,
    keys,
    number,
    original,
    plain,
    references,
    validate,
)

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


def migrate(db):
    db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
    if not db.execute("SELECT 1 FROM cms_state").fetchone():
        initial = version(db, original(), "Original design", "System")
        db.execute("INSERT INTO cms_state VALUES (1,1,?,?)", (initial, initial))


def read(db, ident):
    row = db.execute(
        "SELECT document FROM cms_versions WHERE id=?", (number(ident),)
    ).fetchone()
    check(row, "Version not found.", 404)
    doc = json.loads(row["document"])
    validate(doc)
    return doc


def applied(db):
    return read(db, db.execute("SELECT applied FROM cms_state").fetchone()[0])


def review(db, doc, *, applying=False):
    validate(doc)
    for _, image, visible in references(doc):
        row = db.execute(
            "SELECT rights FROM cms_media WHERE id=?", (image["id"],)
        ).fetchone()
        check(row, "An image is missing. Select a replacement.", 409)
        if applying and visible:
            check(
                row["rights"] != "unverified",
                "Review image rights before applying this design.",
                409,
            )


def preview(db, data):
    """Look up a saved snapshot without changing the shared draft or revision."""
    source = "version" if "version" in data else "document"
    check(
        data.keys() - {"revision"} == {"action", source},
        "Select a single preview source.",
    )
    if source == "version":
        return read(db, data[source])
    review(db, data[source])
    return data[source]


def version(db, doc, action, actor, source=None):
    review(db, doc, applying=action == "Applied")
    ident = db.execute(
        "INSERT INTO cms_versions(document,action,editor,source) VALUES (?,?,?,?)",
        (json.dumps(doc, ensure_ascii=False), action, actor, source),
    ).lastrowid
    db.executemany(
        "INSERT INTO cms_usage(version,media,slot,visible) VALUES (?,?,?,?)",
        (
            (ident, image["id"], slot, visible)
            for slot, image, visible in references(doc)
        ),
    )
    return ident


def dashboard(db, demo):
    state = dict(db.execute("SELECT * FROM cms_state").fetchone())
    media = {
        row["id"]: dict(row) | {"usage": []}
        for row in db.execute("""
        SELECT id,name,alt,rights,provenance,licence,width,height,length(photo) AS bytes,uploader,created
        FROM cms_media ORDER BY id DESC""")
    }
    for row in db.execute("SELECT * FROM cms_usage ORDER BY version DESC"):
        media[row["media"]]["usage"].append(dict(row))
    history = [
        dict(row)
        for row in db.execute(
            "SELECT id,action,source,editor,created FROM cms_versions ORDER BY id DESC"
        )
    ]
    return state | {
        "document": read(db, state["draft"]),
        "history": history,
        "media": list(media.values()),
        "defaults": original(),
        "info": component("info"),
        "fonts": list(FONTS),
        "columns": COLUMNS,
        "demo": demo,
    }


def photo(db, ident, thumb, admin, demo):
    if not admin and (thumb or not demo or not in_use(db, ident)):
        return None
    column = "thumb" if thumb else "photo"
    row = db.execute(f"SELECT {column} FROM cms_media WHERE id=?", (ident,)).fetchone()
    return row[0] if row else None


def in_use(db, ident):
    return db.execute(
        """SELECT 1 FROM cms_usage JOIN cms_state ON version=applied
                         WHERE media=? AND visible=1""",
        (ident,),
    ).fetchone()


def thumbnail(photo):
    with Image.open(io.BytesIO(photo)) as image:
        dimensions = image.size
        image.thumbnail((360, 240))
        buf = io.BytesIO()
        image.save(buf, format="WEBP", quality=80)
        return (*dimensions, photo, buf.getvalue())


def change_media(db, data, actor, upload):
    action = data["action"]
    if action == "delete":
        keys(data, ("action", "revision", "id", "confirm"))
        ident = number(data["id"])
        check(data["confirm"] is True, "Confirm deletion.")
        check(
            not db.execute(
                "SELECT 1 FROM cms_usage WHERE media=?", (ident,)
            ).fetchone(),
            "A saved version still uses this image.",
            409,
        )
        check(
            db.execute("DELETE FROM cms_media WHERE id=?", (ident,)).rowcount,
            "Image not found.",
            404,
        )
        return ident
    fields = ("name", "alt", "rights", "provenance", "licence")
    parameters = {
        "upload": ("photo",),
        "replace": ("id", "confirm", "photo"),
        "metadata": ("id",),
    }
    keys(data, ("action", "revision", *fields, *parameters[action]))
    plain(data["name"], 160, True)
    plain(data["alt"], 240)
    check(
        data["rights"] in ("unverified", "demo", "owned", "licensed"),
        "Select a rights status.",
    )
    for key in ("provenance", "licence"):
        plain(data[key], 500, data["rights"] != "unverified")
    metadata = tuple(data[key] for key in fields)
    if action == "replace":
        ident = number(data["id"])
        check(data["confirm"] is True, "Confirm replacement.")
        check(
            db.execute("SELECT 1 FROM cms_media WHERE id=?", (ident,)).fetchone(),
            "Image not found.",
            404,
        )
        # Never reuse a URL or change bytes belonging to any version. Removing an
        # unused original and inserting its successor share the audit transaction.
        db.execute(
            """DELETE FROM cms_media WHERE id=?
                      AND NOT EXISTS (SELECT 1 FROM cms_usage WHERE media=?)""",
            (ident, ident),
        )
    if action in ("upload", "replace"):
        check(upload, "Upload a valid image.")
        return db.execute(
            """INSERT INTO cms_media
            (name,alt,rights,provenance,licence,width,height,photo,thumb,uploader)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (*metadata, *upload, actor),
        ).lastrowid
    ident = number(data["id"])
    check(
        data["rights"] != "unverified" or not in_use(db, ident),
        "Remove the image from the applied demo before revoking its clearance.",
        409,
    )
    check(
        db.execute(
            """UPDATE cms_media SET name=?,alt=?,rights=?,provenance=?,licence=?
                        WHERE id=?""",
            (*metadata, ident),
        ).rowcount,
        "Image not found.",
        404,
    )
    return ident


def change(db, data, actor, demo, upload=None):
    """Must run after BEGIN IMMEDIATE. One revision guards both the library and draft."""
    state = db.execute("SELECT * FROM cms_state").fetchone()
    check(
        number(data.get("revision")) == state["revision"],
        "Another edit was saved. Reload the editor before continuing.",
        409,
    )
    action = data.get("action")
    if action in ("upload", "replace", "metadata", "delete"):
        target = change_media(db, data, actor, upload)
    else:
        check(action in ("save", "restore", "apply", "reset"), "Unknown editor action.")
        source = state["draft"]
        if action == "save":
            keys(data, ("action", "revision", "document"))
            doc = data["document"]
            label = "Draft"
        else:
            keys(
                data,
                ("action", "revision", "confirm", "version")
                if action == "restore"
                else ("action", "revision", "confirm"),
            )
            check(data["confirm"] is True, "Confirmation required.")
            if action == "apply":
                check(demo, "Applying changes requires demo mode.", 403)
                label = "Applied"
            else:
                source = 1 if action == "reset" else number(data["version"])
                label = "Reset" if action == "reset" else "Restored"
            doc = read(db, source)
        target = version(db, doc, label, actor, source)
        db.execute(
            "UPDATE cms_state SET draft=?,applied=? WHERE id=1",
            (target, target if action == "apply" else state["applied"]),
        )
    db.execute("UPDATE cms_state SET revision=revision+1 WHERE id=1")
    return str(target)
