"""Public metadata and explicit, revocable newsletter consent."""

import hmac
import json
import os
import re
import time
from html import escape, unescape

from auth import token, token_verifier

from . import accounts, eligibility, gallery, mail, market, parcels
from .common import check, field, rows

SCHEMA = """
CREATE TABLE seo(path TEXT PRIMARY KEY,title TEXT,description TEXT);
CREATE TABLE consent(email TEXT PRIMARY KEY,key TEXT UNIQUE,expires INTEGER,confirmed TEXT);
CREATE TABLE consent_log(id INTEGER PRIMARY KEY,contact TEXT,event TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE campaigns(id INTEGER PRIMARY KEY,subject TEXT,body TEXT,recipients INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP)
"""


def paths(db):
    return {"/": "Home", "/collections": "Collections"} | {
        "/products/" + r["id"]: r["name"]
        for r in db.execute("SELECT id,name FROM storefront_products")
    }


def sitemap(db, base, pages=()):
    urls = "".join(
        "<url><loc>" + escape(base + path) + "</loc></url>"
        for path in [*paths(db), *("/pages/" + page["slug"] for page in pages)]
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + urls
        + "</urlset>"
    ).encode()


def metadata(db, html, path, base, page=None, doc=None, public_file=None):
    path = "/" if path == "/index.html" else path
    if not page and path not in paths(db):
        return html.replace(
            "</head>", '<meta name="robots" content="noindex" /></head>'
        )
    original = unescape(html.split("<title>")[1].split("</title>")[0])
    site = doc["brand"]["name"] if doc else original.split(" | ")[0]
    title = original if path == "/" else "Collections | " + site
    desc = "Browse the " + site + " collection."
    image = ""
    if doc:
        cover = next(
            (
                s["image"]
                for s in doc["sections"]
                if s["visible"] and s["kind"] == "banner" and s["image"]
            ),
            doc["brand"]["logo"],
        )
        if cover:
            image = f"/cms-media/{cover['id']}.webp"
        if path == "/collections":
            tpl = doc["templates"]["collection"]
            title = (tpl["title"] or "Collections") + " | " + site
            desc = tpl["description"] or desc
    if page:
        title = page["seoTitle"] or page["title"] + " | " + site
        desc = page["seoDescription"] or page["title"]
    url = base + path
    tags = ""
    if path.startswith("/products/"):
        item = dict(
            db.execute(
                "SELECT id,name,image,description FROM products WHERE id=?",
                (path.split("/")[-1],),
            ).fetchone()
        )
        if public_file:
            gallery.populate(db, {item["id"]: item}, public_file)
        image = item["image"]
        title = item["name"] + " | " + site
        desc = item["description"]
        demo = (
            db.execute("SELECT mode FROM instance_mode WHERE id=1").fetchone()[0]
            == "demo"
        )
        us = market.currency(db) == "USD"
        rules = eligibility.reviews(db) if us else {}
        offers = [
            {
                "@type": "Offer",
                "sku": v["sku"],
                "url": url,
                "priceCurrency": market.currency(db),
                "price": f"{v['price'] / 100:.2f}",
                "availability": "https://schema.org/"
                + (
                    "InStock"
                    if v["stock"]
                    and parcels.approved([dict(v)], demo)
                    and (
                        not us
                        or eligibility.permitted(rules.get(v["id"]), demo, "parcel")
                    )
                    else "OutOfStock"
                ),
            }
            for v in db.execute(
                "SELECT * FROM variants WHERE product_id=? AND active=1", (item["id"],)
            )
        ]
        product = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": item["name"],
            "image": base + image,
            "description": desc,
            "offers": offers,
        }
        tags += (
            '<script type="application/ld+json">'
            + json.dumps(product).replace("<", "\\u003c")
            + "</script>"
        )
    custom = db.execute("SELECT * FROM seo WHERE path=?", (path,)).fetchone()
    if custom and not page:
        title, desc = custom["title"], custom["description"]
    tags += f'<link rel="canonical" href="{escape(url)}" /><meta name="description" content="{escape(desc)}" />'
    for key, value in {
        "title": title,
        "description": desc,
        "url": url,
        "image": base + image,
        "type": "product" if path.startswith("/products/") else "website",
    }.items():
        if key == "image" and not image:
            continue
        tags += f'<meta property="og:{key}" content="{escape(value)}" />'
    tags += '<meta name="twitter:card" content="summary_large_image" />'
    return re.sub(
        r"<title>[\s\S]*?</title>",
        lambda m: "<title>" + escape(title) + "</title>" + tags,
        html,
        count=1,
    )


def history(db, email, event):
    db.execute(
        "INSERT INTO consent_log(contact,event) VALUES(?,?)",
        (token_verifier(email), event),
    )


def subscribe(db, email, now):
    db.execute("INSERT OR IGNORE INTO subscriptions VALUES(?,?)", (email, now))
    current = db.execute("SELECT * FROM consent WHERE email=?", (email,)).fetchone()
    if current and (current["confirmed"] or current["expires"] > now):
        return
    key = token()
    db.execute(
        "INSERT OR REPLACE INTO consent VALUES(?,?,?,NULL)", (email, key, now + 86400)
    )
    history(db, email, "Newsletter requested")
    mail.enqueue(db, "newsletter", email, consent=key)


def remove(db, email):
    db.execute("DELETE FROM subscriptions WHERE email=?", (email,))
    db.execute("DELETE FROM consent WHERE email=?", (email,))
    db.execute(
        "DELETE FROM outbox WHERE recipient=? AND kind IN ('newsletter','campaign')",
        (email,),
    )
    history(db, email, "Unsubscribed")


def respond(db, user, demo, data):
    if data.get("action") == "leave" and user:
        remove(db, user["email"])
        return {"ok": True}
    link = field(data, "link")
    key = link.partition(".")[0]
    check(
        link.isascii() and hmac.compare_digest(accounts.signed(db, demo, key), link),
        "Invalid link.",
        403,
    )
    entry = db.execute("SELECT * FROM consent WHERE key=?", (key,)).fetchone()
    check(entry, "Subscription unavailable.", 404)
    if data.get("action") == "confirm":
        check(
            not entry["confirmed"] and entry["expires"] > time.time(),
            "Link expired.",
            409,
        )
        db.execute(
            "UPDATE consent SET confirmed=CURRENT_TIMESTAMP,key=? WHERE key=?",
            (token(), key),
        )
        history(db, entry["email"], "Confirmed promotional email")
    else:
        check(data.get("action") == "unsubscribe")
        remove(db, entry["email"])
    return {"ok": True}


def content(db, row, demo, base, values):
    key = values["consent"]
    entry = db.execute(
        "SELECT * FROM consent JOIN subscriptions USING(email) WHERE key=? AND email=?",
        (key, row["recipient"]),
    ).fetchone()
    if not entry:
        return None
    if row["kind"] == "newsletter":
        if entry["confirmed"] or time.time() >= entry["expires"]:
            return None
        return (
            "Confirm newsletter signup",
            "Confirm to receive promotional emails. Ignore this message to decline.\n"
            + base
            + "/#confirm="
            + accounts.signed(db, demo, key),
        )
    if not entry["confirmed"]:
        return None
    campaign = db.execute(
        "SELECT * FROM campaigns WHERE id=?", (values["campaign"],)
    ).fetchone()
    footer = "" if demo else sender_footer()
    return campaign["subject"], (
        campaign["body"]
        + footer
        + "\n\nUnsubscribe\n"
        + base
        + "/#unsubscribe="
        + accounts.signed(db, demo, key)
    )


def sender_footer():
    sender = os.getenv("MARKETING_SENDER", "").strip()
    postal = os.getenv("MARKETING_POSTAL_ADDRESS", "").strip()
    check(
        sender and postal,
        "Configure the verified marketing sender and postal address first.",
        409,
    )
    return "\n\n" + sender + "\n" + postal


def dashboard(db, user, demo, query):
    return {
        "pages": paths(db),
        "seo": rows(db, "SELECT * FROM seo"),
        "campaigns": rows(
            db, "SELECT id,subject,recipients,created FROM campaigns ORDER BY id DESC"
        ),
        "subscribers": rows(
            db,
            "SELECT email,confirmed FROM subscriptions LEFT JOIN consent USING(email) ORDER BY email",
        ),
    }


def change(db, user, demo, data):
    action = field(data, "action")
    if action in ("seo", "reset-seo"):
        path = field(data, "path")
        check(path in paths(db))
        if action == "reset-seo":
            db.execute("DELETE FROM seo WHERE path=?", (path,))
            return path
        db.execute(
            "INSERT OR REPLACE INTO seo VALUES(?,?,?)",
            (path, field(data, "title", 100), field(data, "description", 300)),
        )
        return path
    if action == "unsubscribe":
        email = field(data, "email", 254)
        check(
            db.execute("SELECT 1 FROM subscriptions WHERE email=?", (email,)).fetchone()
        )
        remove(db, email)
        return "Subscriber removed"
    check(action == "campaign")
    if not demo:
        sender_footer()
    audience = rows(
        db,
        "SELECT email,key FROM consent JOIN subscriptions USING(email) WHERE confirmed IS NOT NULL",
    )
    segment = data.get("segment", "all")
    check(segment in ("all", "new", "returning", "buyers"))
    if segment != "all":

        def eligible(email):
            count = db.execute(
                "SELECT count(*) FROM orders o JOIN users u ON u.id=o.customer_id WHERE u.email=? AND o.payment='paid'",
                (email,),
            ).fetchone()[0]
            return (
                count == 0
                if segment == "new"
                else count >= (2 if segment == "returning" else 1)
            )

        audience = [r for r in audience if eligible(r["email"])]
    check(audience, "No confirmed subscribers.", 409)
    subject = field(data, "subject")
    check("\n" not in subject)
    cid = db.execute(
        "INSERT INTO campaigns(subject,body,recipients) VALUES(?,?,?)",
        (subject, field(data, "body", 6000), len(audience)),
    ).lastrowid
    for member in audience:
        mail.enqueue(
            db, "campaign", member["email"], campaign=cid, consent=member["key"]
        )
    return cid
