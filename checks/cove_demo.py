"""Run the optional Cove & Clay storefront on loopback using only demo providers."""

import base64
import json
import os
from contextlib import closing
from pathlib import Path

from cms.content import block, link, page_template, section, starter

ASSETS = Path(__file__).with_name("cove")


def encoded(name):
    return base64.b64encode((ASSETS / name).read_bytes()).decode("ascii")


def design(products, asset):
    hero = asset(
        "hero.webp",
        "Framed coastal print, fluted vase, stoneware fruit bowl and sienna linen",
    )
    room = asset(
        "morning.webp", "Cobalt mugs and a pinstriped throw in a sunlit room by the sea"
    )
    film = asset(
        "sail.mp4", "Two sailboats cross a sheltered bay beneath a terracotta sun"
    )

    def sec(kind, **kw):
        return section(kind) | {"blocks": []} | kw

    def narrow(s):
        for v in s["layout"].values():
            v["width"] = "narrow"
        return s

    def button(label, path, style="solid"):
        return block(label=label, link=path, style=style)

    collection = [
        link("Art prints", "/collections?category=Art%20prints"),
        link("Ceramics", "/collections?category=Ceramics"),
        link("Textiles", "/collections?category=Textiles"),
    ]
    shop = link("Shop")
    studio = link("Our studio", "page:studio")
    faq = link("Help", "page:help")
    track = link("Track order", "/tracking")
    contact = link("Contact", "action:support")
    questions = [
        block(
            title="How much is delivery?",
            description="Standard delivery is $9.95 in the contiguous US and free on orders of $100 or more there. Delivery to Alaska and Hawaii is $19.95. Check the order review for your delivery estimate.",
        ),
        block(
            title="Do the prints come framed?",
            description="The prints arrive unframed. We show them in oak frames to help you picture the scale. Choose a size on the product page when more than one is available.",
        ),
        block(
            title="How do I follow my order?",
            description="Save the private tracking link on your confirmation page. Open it again to check your order status.",
            link="/tracking",
            label="Track an order",
        ),
        block(
            title="How do I request a return?",
            description="Have your order details handy and send the team a return request. Include the item and the reason for the return.",
            link="action:returns",
            label="Request a return",
        ),
    ]
    doc = starter()
    doc["brand"].update(
        name="Cove & Clay",
        tagline="Coastal homewares and art prints",
        primary="#153f3b",
        secondary="#ffdda3",
        background="#fffdf8",
        header="#fffdf8",
        text="#18352f",
        footer="#133934",
        headingFont="Georgia",
        bodyFont="DM Sans",
        headerHeight=77,
        width=1320,
        headingSize=44,
        spacing=20,
        radius=6,
        size=15,
        borderWidth=1,
    )
    doc["header"].update(
        sticky=False, mobile="drawer", items=[shop, *collection, studio, track]
    )
    doc["footer"].update(
        description="Ceramics, textiles and art for life by the water.",
        copyright="© Cove & Clay · Local demonstration store",
        showSocial=False,
        showContact=False,
        groups=[
            {
                "title": "Shop",
                "visible": True,
                "items": [link("All products"), *collection],
            },
            {
                "title": "Customer care",
                "visible": True,
                "items": [track, faq, link("Returns", "action:returns"), contact],
            },
            {
                "title": "Cove & Clay",
                "visible": True,
                "items": [
                    studio,
                    link("My account", "/account"),
                    link("Privacy", "action:privacy"),
                ],
            },
        ],
    )
    wide = asset("banner.webp", "The shoreline collection on a sunlit oak sideboard")
    portrait = asset(
        "portrait.webp", "The shoreline collection on a sunlit oak sideboard"
    )
    banner = sec(
        "banner",
        label="The shoreline collection",
        heading="At home",
        accent="by the sea",
        description="Art prints, ceramics and soft linens.",
        image=wide,
        mobileImage=portrait,
        opacity=3,
        overlay="#092f2b",
        x=30,
        y=48,
        blocks=[button("Shop the collection", "/collections", "accent")],
    )
    for d, h in [("desktop", 465), ("tablet", 387), ("mobile", 492)]:
        banner["layout"][d]["height"] = h
    video = narrow(
        sec(
            "video",
            align="center",
            heading="Harbor Hours in motion",
            description="Watch the wind catch the sails in our six-second animated print.",
            clip=film,
            blocks=[
                button("Explore Harbor Hours", products["Harbor Hours"])
                | {"align": "center"}
            ],
        )
    )
    productFAQ = narrow(
        sec("faq", heading="Delivery & returns", blocks=[questions[0], questions[3]])
    )
    doc["templates"]["collection"].update(title="Shop the collection")
    doc["templates"]["product"]["sections"] = [
        next(s for s in doc["templates"]["product"]["sections"] if s["kind"] == "core"),
        productFAQ,
    ]
    doc["pages"] = [
        page_template("about")
        | {
            "id": "studio",
            "slug": "our-studio",
            "title": "Our studio",
            "status": "published",
            "sections": [
                sec(
                    "info",
                    heading="A palette from the shore",
                    description="Cove & Clay started with three colors from a walk along the water. The orange of a sunlit cliff, the deep teal of the bay and the chalky white of a shell appear in our prints, pots and fabrics.",
                    image=hero,
                    blocks=[button("Browse art prints", collection[0]["link"])],
                ),
                video,
            ],
        },
        page_template("faq")
        | {
            "id": "help",
            "slug": "help",
            "title": "How can we help?",
            "status": "published",
            "sections": [
                narrow(sec("faq", heading="Orders & delivery", blocks=questions)),
                narrow(
                    sec(
                        "buttons",
                        heading="",
                        blocks=[button("Contact the studio", "action:support")],
                    )
                ),
            ],
        },
    ]
    doc["sections"] = [
        banner,
        sec("catalog", label="The home shop", heading="Explore the collection"),
        sec(
            "info",
            heading="A slow start",
            description="Pour a second cup and pull up the throw. Pair cobalt brushstrokes with the fine navy stripes of our woven cotton.",
            image=room,
            imageSide="left",
            background="#f4ecdf",
            blocks=[
                button("Shop the mug pair", products["Riviera Mug Pair"]),
                button("Shop the throw", products["Drift Throw"], "outline"),
            ],
        ),
        video,
        sec(
            "newsletter",
            heading="Notes from the studio",
            description="New prints, seasonal colors and the stories behind our collection.",
            submit="Subscribe",
        ),
    ]
    return doc


def seed(app):
    """Build only an untouched demo. All listings and the applied theme commit together."""
    if not app.DEMO or app.SAMPLE_CATALOG or not app.US:
        raise ValueError("Use an empty US demo.")
    with closing(app.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        revision = db.execute("SELECT revision FROM cms_state").fetchone()[0]
        if revision != 1 or db.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            return
        products = {}
        for listing in json.loads(
            (ASSETS / "listings.json").read_text(encoding="utf8")
        ):
            options = listing.pop("options")
            media = listing.pop("gallery")
            listing["photo"] = encoded(listing["photo"])
            listing["price"] = f"{options[0]['price'] / 100:.2f}"
            pid = app.manage_catalog(db, dict(listing, action="save"))["id"]
            products[listing["name"]] = "/products/" + pid
            for index, option in enumerate(options):
                app.manage_variant(
                    db,
                    dict(
                        option,
                        id="" if index else pid,
                        product_id=pid,
                        change=option["stock"],
                        active=True,
                        reason="Demo stock",
                    ),
                )
            for entry in media:
                name = entry["file"]
                upload = (
                    app.cms.video.ingest(encoded(name))
                    if name.endswith(".mp4")
                    else ((ASSETS / name).read_bytes(), None)
                )
                app.store.gallery.change(
                    db,
                    {"id": pid, "action": "add", "label": entry["label"]},
                    upload,
                    app.public_file,
                )

        def edit(action, upload=None, **changes):
            nonlocal revision
            target = app.cms.change(
                db,
                dict(action=action, revision=revision, **changes),
                "Local demo",
                True,
                upload,
            )
            revision += 1
            return int(target)

        def asset(name, alt):
            video = name.endswith(".mp4")
            if video:
                poster, data = app.cms.video.ingest(encoded(name))
                upload = (*app.cms.thumbnail(poster), data)
            else:
                upload = app.cms.thumbnail((ASSETS / name).read_bytes())
            ident = edit(
                "upload",
                upload,
                name=name,
                alt=alt,
                rights="demo",
                provenance="Original demo illustration"
                if video
                else "AI-generated demo photography",
                licence="Local test store only",
                photo="",
                **({"video": True} if video else {}),
            )
            return {"id": ident, "alt": alt}

        edit("save", document=design(products, asset))
        edit("apply", confirm=True)


def main():
    # Do not pick up real provider settings or a user-specified live database.
    for key in list(os.environ):
        if key.upper().startswith(
            (
                "MCF_",
                "FOAMFIELD_",
                "STRIPE_",
                "MAIL_",
                "ADMIN_",
                "DRIVER_",
                "STAFF_",
                "OFFSITE_",
                "STORE_",
                "SMTP_",
                "SHIPPO_",
                "BACKUP_",
            )
        ) or key.upper() in ("PUBLIC_URL", "LOCAL_POSTCODES"):
            os.environ.pop(key)
    database = ASSETS.parents[1] / "work" / "mixed-gallery-demo.sqlite3"
    os.environ.update(
        DEMO_MODE="1",
        DEMO_SAMPLE_CATALOG="0",
        STORE_MARKET="US",
        MCF_MODE="disabled",
        DATABASE_PATH=str(database),
        PORT="4331",
    )
    import server

    seed(server)
    with server.StorefrontServer(("127.0.0.1", 4331), server.Handler) as http:
        print("Cove & Clay demo at http://127.0.0.1:4331/", flush=True)
        http.serve_forever()


if __name__ == "__main__":
    main()
