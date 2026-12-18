"""Ordered product media. The existing photo column also holds MP4 posters."""

import json

from auth import token

from .common import check, field

SCHEMA = """
CREATE INDEX gallery_product ON gallery(product_id);
CREATE TABLE gallery_clips(media TEXT PRIMARY KEY REFERENCES gallery(id) ON DELETE CASCADE, data BLOB NOT NULL);
CREATE TABLE gallery_layout(product_id TEXT PRIMARY KEY, sequence TEXT NOT NULL)
"""


def sequence(db, pid):
    saved = db.execute(
        "SELECT sequence FROM gallery_layout WHERE product_id=?", (pid,)
    ).fetchone()
    return json.loads(saved[0]) if saved else []


def save(db, pid, keys):
    db.execute(
        "INSERT OR REPLACE INTO gallery_layout VALUES(?,?)", (pid, json.dumps(keys))
    )


def populate(db, products, public_file):
    """Fetch metadata in bulk, never the videos or photo bytes."""
    params = tuple(products) if len(products) == 1 else ()
    where = " WHERE product_id=?" if params else ""
    layouts = {
        pid: json.loads(order)
        for pid, order in db.execute(
            "SELECT product_id,sequence FROM gallery_layout" + where, params
        )
        if pid in products
    }
    entries = {}
    for pid, item in products.items():
        media = entries[pid] = {
            "main": {"id": "main", "url": item["image"], "label": "Product photo"}
        }
        packaging = pid + "-packaging.webp"
        if public_file(packaging):
            media["packaging"] = {
                "id": "packaging",
                "url": "/" + packaging,
                "label": "Retail packaging",
            }
    for key, pid, label, clip in db.execute(
        """SELECT g.id,g.product_id,g.label,c.media FROM gallery g
           LEFT JOIN gallery_clips c ON c.media=g.id"""
        + where
        + " ORDER BY g.rowid",
        params,
    ):
        if pid in products:
            entry = {"id": key, "url": f"/gallery-photos/{key}.webp", "label": label}
            if clip:
                entry["video"] = f"/gallery-photos/{key}.mp4"
            entries[pid][key] = entry
    for pid, item in products.items():
        media = entries[pid]
        ordered = [media.pop(k) for k in layouts.get(pid, []) if k in media]
        ordered.extend(media.values())
        item["cover"], item["gallery"] = ordered[0], ordered[1:]
        item["image"] = ordered[0]["url"]


def snapshot(db, pid, public_file):
    product = db.execute("SELECT image FROM products WHERE id=?", (pid,)).fetchone()
    check(product, "Product not found.", 404)
    item = dict(product)
    populate(db, {pid: item}, public_file)
    return [item["cover"], *item["gallery"]]


def change(db, data, upload, public_file):
    pid = field(data, "id")
    media = snapshot(db, pid, public_file)
    action = field(data, "action")
    if action == "add":
        poster, clip = upload
        uploads = [m for m in media if m["id"] not in ("main", "packaging")]
        videos = sum("video" in m for m in uploads)
        if clip is not None:
            check(videos < 4, "A product can have up to four gallery videos.")
        else:
            check(
                len(uploads) - videos < 10,
                "A product can have up to ten uploaded gallery photos.",
            )
        key = token()
        db.execute(
            "INSERT INTO gallery VALUES(?,?,?,?)",
            (key, pid, field(data, "label", 100), poster),
        )
        if clip is not None:
            db.execute("INSERT INTO gallery_clips VALUES(?,?)", (key, clip))
        return snapshot(db, pid, public_file)
    keys = [m["id"] for m in media]
    if action == "arrange":
        order = data.get("order")
        check(
            data.get("previous") == keys, "Gallery changed. Reopen it and retry.", 409
        )
        check(
            isinstance(order, list)
            and len(order) == len(keys)
            and all(isinstance(k, str) for k in order)
            and set(order) == set(keys),
            "Choose each item from this gallery once.",
        )
        cover = media[keys.index(order[0])]
        check(
            cover["url"] and not cover.get("video"), "Choose a photo as the main image."
        )
        save(db, pid, order)
    elif action == "remove":
        key = field(data, "photo_id")
        check(key in keys and key not in ("main", "packaging"), "Media not found.", 404)
        check(key != keys[0], "Choose another main photo before removing this one.")
        db.execute("DELETE FROM gallery_clips WHERE media=?", (key,))
        db.execute("DELETE FROM gallery WHERE id=? AND product_id=?", (key, pid))
        db.execute(
            "UPDATE merchandising SET photo='' WHERE photo=?",
            (f"/gallery-photos/{key}.webp",),
        )
        keys.remove(key)
        save(db, pid, keys)
    else:
        check(False, "Unknown gallery action.")
    return snapshot(db, pid, public_file)


def duplicate(db, pid, new):
    mapping = {"main": "main"}
    for (old,) in db.execute(
        "SELECT id FROM gallery WHERE product_id=? ORDER BY rowid", (pid,)
    ):
        key = mapping[old] = token()
        db.execute(
            "INSERT INTO gallery SELECT ?,?,label,photo FROM gallery WHERE id=?",
            (key, new, old),
        )
        db.execute(
            "INSERT INTO gallery_clips SELECT ?,data FROM gallery_clips WHERE media=?",
            (key, old),
        )
    order = sequence(db, pid)
    if order:
        if order[0] not in mapping:
            order = ["main"] + [k for k in order if k != "main"]
        save(db, new, [mapping[k] for k in order if k in mapping])
