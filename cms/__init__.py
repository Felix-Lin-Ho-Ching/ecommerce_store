"""Versioned storefront data. The caller owns the transaction and session check."""

import io
import json
import secrets
import time
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs

from PIL import Image

from . import content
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


def migrate(db, demo=True):
    db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
    if not db.execute("SELECT 1 FROM cms_state").fetchone():
        initial = version(
            db, original() if demo else content.starter(), "Original design", "System"
        )
        db.execute("INSERT INTO cms_state VALUES (1,1,?,?)", (initial, initial))


def read(db, ident):
    row = db.execute(
        "SELECT document FROM cms_versions WHERE id=?", (number(ident),)
    ).fetchone()
    check(row, "Version not found.", 404)
    doc = content.upgrade(json.loads(row["document"]))
    validate(doc)
    return doc


def applied(db, demo=True):
    state = db.execute(
        "SELECT applied,action FROM cms_state JOIN cms_versions ON applied=cms_versions.id"
    ).fetchone()
    if not demo and state["action"] not in PUBLICATIONS:
        return content.starter()
    return read(db, state["applied"])


def review(db, doc, *, applying=False, publishing=False):
    validate(doc)
    for _, image, visible in references(doc):
        row = db.execute(
            "SELECT rights,provenance,licence FROM cms_media WHERE id=?", (image["id"],)
        ).fetchone()
        check(row, "An image is missing. Select a replacement.", 409)
        if publishing and visible:
            check(
                row["rights"] in ("owned", "licensed")
                and row["provenance"].strip()
                and row["licence"].strip(),
                "Public images need an ownership or licence record with source and permission.",
                409,
            )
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
        data.keys() - {"revision", "view"} == {"action", source},
        "Select a single preview source.",
    )
    plain(data.get("view", "home"), 80, True)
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
        dict(row) | {"pages": json.loads(row["pages"])}
        for row in db.execute("""
            SELECT id,action,source,editor,created,
            (SELECT json_group_object(json_extract(value,'$.id'),json_extract(value,'$.title'))
             FROM json_each(document,'$.pages')) AS pages
            FROM cms_versions ORDER BY id DESC""")
    ]
    return state | {
        "document": read(db, state["draft"]),
        "history": history,
        "media": list(media.values()),
        "defaults": original() if demo else content.starter(),
        "starter": content.starter(),
        "components": {k: content.section(k) for k in content.KINDS if k != "core"},
        "types": content.KINDS,
        "actions": content.ACTIONS + (content.DEMO_ACTIONS if demo else []),
        "link": content.link(),
        "block": content.block(),
        "policies": content.POLICY,
        "pageTypes": {k: content.page_template(k) for k in content.PAGES},
        "info": component("info"),
        "fonts": list(FONTS),
        "columns": COLUMNS,
        "demo": demo,
    }


def photo(db, ident, thumb, admin, demo):
    if not admin and (thumb or not in_use(db, ident, demo)):
        return None
    column = "thumb" if thumb else "photo"
    row = db.execute(f"SELECT {column} FROM cms_media WHERE id=?", (ident,)).fetchone()
    return row[0] if row else None


def in_use(db, ident, demo=True):
    return db.execute(
        """SELECT 1 FROM cms_usage JOIN cms_state ON version=applied
                         JOIN cms_versions v ON v.id=version JOIN cms_media m ON m.id=media
                         WHERE media=? AND visible=1 AND (? OR (v.action IN ('Published','Rolled back') AND m.rights IN ('owned','licensed')))""",
        (ident, demo),
    ).fetchone()


def thumbnail(photo):
    with Image.open(io.BytesIO(photo)) as image:
        dimensions = image.size
        image.thumbnail((360, 240))
        buf = io.BytesIO()
        image.save(buf, format="WEBP", quality=80)
        return (*dimensions, photo, buf.getvalue())


def change_media(db, data, actor, upload, demo):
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
        data["rights"] in ("owned", "licensed")
        or (demo and data["rights"] == "demo")
        or not in_use(db, ident, demo),
        "Remove the image from the website before revoking its clearance.",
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


def change(db, data, actor, demo, upload=None, session=""):
    """Must run after BEGIN IMMEDIATE. One revision guards both the library and draft."""
    state = db.execute("SELECT * FROM cms_state").fetchone()
    check(
        number(data.get("revision")) == state["revision"],
        "Another edit was saved. Reload the editor before continuing.",
        409,
    )
    action = data.get("action")
    if action in ("upload", "replace", "metadata", "delete"):
        target = change_media(db, data, actor, upload, demo)
    elif action == "publish":
        keys(data, ("action", "revision", "version", "token", "confirm", "clearance"))
        check(
            not demo and data["confirm"] is True and data["clearance"] is True,
            "Confirm publication and commercial rights.",
            403,
        )
        plain(data["token"], 100, True)
        check(
            session
            and db.execute(
                "DELETE FROM cms_reviews WHERE session_hash=? AND token_hash=? AND revision=? AND version=? AND expires>?",
                (
                    session,
                    digest(data["token"]),
                    state["revision"],
                    number(data["version"]),
                    int(time.time()),
                ),
            ).rowcount,
            "Preview this version again before publishing.",
            409,
        )
        doc, label = candidate(db, state, data["version"])
        reserve(db, doc)
        target = version(db, doc, label, actor, data["version"])
        db.execute("UPDATE cms_state SET draft=?,applied=?", (target, target))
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
        if action == "apply":
            eligible(db, doc, True)
            reserve(db, doc)
        target = version(db, doc, label, actor, source)
        db.execute(
            "UPDATE cms_state SET draft=?,applied=? WHERE id=1",
            (target, target if action == "apply" else state["applied"]),
        )
    db.execute("UPDATE cms_state SET revision=revision+1 WHERE id=1")
    return str(target)


PUBLICATIONS = ("Published", "Rolled back")


def digest(value):
    return sha256(value.encode()).hexdigest()


def pages(doc):
    return {p["id"]: p for p in doc["pages"] if p["status"] == "published"}


def resolve(db, doc, slug):
    current = pages(doc)
    for page in current.values():
        if page["slug"] == slug:
            return page
    old = db.execute("SELECT page_id FROM cms_paths WHERE slug=?", (slug,)).fetchone()
    check(old and old[0] in current, "Page not found.", 404)
    return current[old[0]]


def reserve(db, doc):
    db.executemany(
        "INSERT OR IGNORE INTO cms_paths VALUES(?,?)",
        ((p["slug"], p["id"]) for p in pages(doc).values()),
    )


def menu_links(items):
    for item in items:
        yield item["link"]
        yield from menu_links(item["children"])


def eligible(db, doc, demo):
    """Check every public reference again under the same write lock as the pointer swap."""
    public = pages(doc)
    check(
        demo or not doc["brand"]["sample"],
        "Remove the sample theme before publishing.",
        409,
    )
    for p in public.values():
        previous = db.execute(
            "SELECT page_id FROM cms_paths WHERE slug=?", (p["slug"],)
        ).fetchone()
        check(
            not previous or previous[0] == p["id"],
            "This address belongs to another page or redirect.",
            409,
        )
        if p["type"] in content.POLICY:
            check(
                p["approved"]
                and any(
                    s.get("description", "").strip()
                    or any(
                        b["description"].strip() for b in s["blocks"] if b["visible"]
                    )
                    for s in p["sections"]
                    if s["visible"]
                ),
                "Supply the policy text and record merchant approval before publishing.",
                409,
            )
    links = set(menu_links(doc["header"]["items"]))
    footer = doc["footer"]
    if footer["showMenus"]:
        for g in footer["groups"]:
            if g["visible"]:
                links.update(menu_links(g["items"]))
    if footer["showSocial"]:
        links.update(menu_links(footer["social"]))
    if doc["announcement"]["visible"]:
        links.update(i["link"] for i in doc["announcement"]["items"])
    for _, items, active in content.regions(doc):
        if not active:
            continue
        for s in items:
            if not s["visible"]:
                continue
            check(demo or not s.get("bundled"), "Replace the sample banner image.", 409)
            for b in s["blocks"]:
                if not b["visible"]:
                    continue
                link = b["link"]
                check(
                    link or not b["label"].strip(),
                    "Select a destination for each button.",
                    409,
                )
                if s["kind"] == "featured":
                    check(
                        link.startswith("/products/"),
                        "Select a product for each featured product.",
                        409,
                    )
                if s["kind"] == "collections":
                    check(
                        link.startswith("/collections"),
                        "Select a collection for each featured collection.",
                        409,
                    )
                links.add(link)
    for link in links:
        if link.startswith("page:"):
            check(
                link[5:] in public,
                "Remove links to unpublished pages or mark the page for publication.",
                409,
            )
        if link.startswith("action:") and link[7:] in content.DEMO_ACTIONS:
            check(
                demo and doc["brand"]["sample"],
                "Replace sample actions with custom destinations.",
                409,
            )
        if link.startswith("/products/"):
            check(
                db.execute(
                    "SELECT 1 FROM storefront_products WHERE id=?", (link[10:],)
                ).fetchone(),
                "Select an active product.",
                409,
            )
        if link.startswith("/collections?") and not (demo and doc["brand"]["sample"]):
            category = parse_qs(link.split("?")[1])["category"][0]
            check(
                db.execute(
                    "SELECT 1 FROM storefront_products WHERE category=?", (category,)
                ).fetchone(),
                "Select an active collection.",
                409,
            )


def candidate(db, state, ident):
    doc = read(db, ident)
    rollback = ident != state["draft"]
    if rollback:
        action = db.execute(
            "SELECT action FROM cms_versions WHERE id=?", (ident,)
        ).fetchone()[0]
        check(
            action in PUBLICATIONS and ident != state["applied"],
            "Choose a prior publication or the current draft.",
            409,
        )
    review(db, doc, publishing=True)
    eligible(db, doc, False)
    return doc, "Rolled back" if rollback else "Published"


def differences(left, right, path=""):
    if left == right:
        return
    if isinstance(left, list) and isinstance(right, list):
        left, right = dict(enumerate(left, 1)), dict(enumerate(right, 1))
    if isinstance(left, dict) and isinstance(right, dict):
        for k in dict.fromkeys([*left, *right]):
            yield from differences(
                left.get(k), right.get(k), f"{path} / {k}" if path else str(k)
            )
    else:
        yield [path, left, right]


def inspect_version(db, data, demo, session):
    prepare = data["action"] == "prepare"
    keys(
        data,
        ("action", "revision", "version") if prepare else ("action", "base", "version"),
    )
    state = db.execute("SELECT * FROM cms_state").fetchone()
    ident = number(data["version"])
    result: dict = {}
    if prepare:
        check(session and not demo, "Production administrator session required.", 403)
        check(
            number(data["revision"]) == state["revision"],
            "Reload the editor before review.",
            409,
        )
        doc, label = candidate(db, state, ident)
        token = secrets.token_urlsafe()
        now = int(time.time())
        db.execute("DELETE FROM cms_reviews WHERE expires<=?", (now,))
        db.execute(
            "INSERT OR REPLACE INTO cms_reviews VALUES(?,?,?,?,?)",
            (session, digest(token), state["revision"], ident, now + 900),
        )
        result.update(token=token, label=label)
        before = applied(db, demo)
    else:
        doc = read(db, ident)
        before = read(db, data["base"])
    return doc, result | {"changes": list(differences(before, doc))}
