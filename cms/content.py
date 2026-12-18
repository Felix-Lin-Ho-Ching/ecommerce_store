"""The entire editor vocabulary. Only fixed components and typed values cross this boundary."""

import json
import re
from copy import deepcopy
from urllib.parse import unquote

DEVICES = ("desktop", "tablet", "mobile")
FONTS = {
    "DM Sans": "'DM Sans', sans-serif",
    "Barlow Condensed": "'Barlow Condensed', sans-serif",
    "System": "system-ui, sans-serif",
    "Georgia": "Georgia, serif",
    "Arial": "Arial, sans-serif",
}
BRAND: dict[str, str | int | dict[str, str] | None] = {
    "name": "Foam Field",
    "logo": None,
    "favicon": None,
    "primary": "#2147ed",
    "secondary": "#ff6b38",
    "background": "#ffffff",
    "text": "#10183f",
    "header": "#ffffff",
    "headerHeight": 73,
    "footer": "#111a43",
    "footerAlign": "left",
    "headingFont": "Barlow Condensed",
    "bodyFont": "DM Sans",
    "size": 15,
    "radius": 5,
    "spacing": 16,
}
GUIDES = [
    ("safety", "Set up a play zone", "Game setup and safety"),
    ("compare", "Find your blaster", "Compare the range"),
    ("shipping", "Get it delivered", "Shipping and local delivery"),
    ("resources", "Product resources", "Manuals and FAQs"),
    ("workshops", "Play workshops", "Attend or host"),
    ("gift", "Gift guide", "Find a toy or accessory"),
]
COPY: dict[str, dict] = {
    "banner": {
        "label": "FOAM DART STOREFRONT",
        "heading": "GEAR UP.",
        "accent": "GAME ON.",
        "description": "Nerf blasters, foam darts and gear for your next backyard game.",
        "image": None,
        "mobileImage": None,
        "x": 50,
        "y": 53,
        "zoom": 100,
        "fit": "cover",
        "overlay": "#111c61",
        "opacity": 0,
    },
    "perks": {
        "items": [
            "Nerf foam play",
            "Local team delivery",
            "Easy return requests",
            "Demo checkout",
        ]
    },
    "catalog": {
        "label": "SHOP THE RANGE",
        "heading": "Shop",
        "description": "",
    },
    "guides": {
        "label": "PLAY GUIDES",
        "heading": "Ready for game day?",
        "description": "",
        "items": [text for _, title, detail in GUIDES for text in (title, detail)],
    },
    "newsletter": {
        "heading": "Newsletter signup",
        "description": "The demo saves signups locally without sending email. Use a fictional .test email.",
    },
    "info": {
        "heading": "New section",
        "description": "",
        "image": None,
        "imageSide": "right",
    },
}
COLUMNS = {
    "banner": 1,
    "perks": 4,
    "catalog": 4,
    "guides": 3,
    "newsletter": 2,
    "info": 2,
}


class Invalid(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def check(condition, message="Invalid editor settings.", status=400):
    if not condition:
        raise Invalid(message, status)


def keys(value, expected):
    check(
        isinstance(value, dict) and value.keys() == set(expected),
        "Unexpected or missing fields.",
    )


def number(value, low=1, high=2**53 - 1):
    check(
        type(value) is int and low <= value <= high,
        f"Enter a whole number from {low} to {high}.",
    )
    return value


def plain(value, limit, required=False):
    check(
        isinstance(value, str)
        and len(value) <= limit
        and (not required or value.strip())
        and not re.search(r"[<>\x00-\x09\x0b-\x1f\ud800-\udfff]", value),
        f"Use plain text up to {limit} characters. Fill in required fields and remove markup.",
    )


def colour(value):
    check(
        isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
        "Use a six-digit hex colour.",
    )


SHOP_LABELS = {
    "add": "Add to cart",
    "options": "Choose options",
    "sold": "Sold out",
    "viewCart": "View cart",
    "checkout": "Checkout",
    "empty": "Your cart is empty.",
    "continue": "Keep shopping",
    "review": "Review order",
    "emptyCatalog": "No products in this category.",
}
BRAND.update(
    tagline="",
    mobileLogo=None,
    width=1280,
    headingSize=44,
    button="solid",
    border="solid",
    borderWidth=1,
    headerText="",
    footerText="",
    sample=True,
    labels=SHOP_LABELS,
)
COLUMNS.update(
    cards=4,
    rich=3,
    buttons=6,
    faq=2,
    contact=3,
    form=1,
    featured=4,
    collections=4,
    slideshow=1,
    video=1,
    divider=1,
    core=4,
)
KINDS = {
    "banner": "Hero banner",
    "perks": "Benefits",
    "catalog": "Product grid",
    "guides": "Content cards",
    "newsletter": "Newsletter",
    "info": "Image with text",
    "cards": "Cards",
    "rich": "Rich text",
    "buttons": "Button group",
    "faq": "FAQ accordion",
    "contact": "Contact information",
    "form": "Contact form",
    "featured": "Featured products",
    "collections": "Featured collections",
    "slideshow": "Image slideshow",
    "video": "Video",
    "divider": "Divider & spacing",
    "core": "Store content",
}
PAGES = {
    "custom": "Custom page",
    "about": "About us",
    "contact": "Contact us",
    "faq": "Frequently asked questions",
    "shipping": "Shipping and delivery",
    "returns": "Returns and refunds",
    "privacy": "Privacy policy",
    "terms": "Terms and conditions",
    "warranty": "Warranty policy",
}
POLICY = ("shipping", "returns", "privacy", "terms", "warranty")
RESERVED = [
    "api",
    "admin",
    "products",
    "product",
    "collections",
    "collection",
    "account",
    "accounts",
    "checkout",
    "cart",
    "orders",
    "tracking",
    "confirmation",
    "login",
    "signup",
    "logout",
    "pages",
    "cms-media",
    "gallery-photos",
    "product-photos",
    "healthz",
    "readyz",
    "index",
    "shop",
    "sitemap",
    "robots",
]
ACTIONS = [
    "support",
    "account",
    "cart",
    "staff",
    "locations",
    "shipping",
    "returns",
    "privacy",
    "register",
    "warranty",
    "compare",
    "gift",
    "partners",
    "workshops",
    "workshop",
    "dealer",
    "host",
    "affiliate",
]
DEMO_ACTIONS = ["safety", "about", "resources"]
CROP = {"x": 50, "y": 50, "zoom": 100, "fit": "cover"}


def link(label="New link", destination="/collections"):
    return {"label": label, "link": destination, "device": "all", "children": []}


def block(**changes):
    return (
        dict(
            title="",
            description="",
            label="",
            link="",
            image=None,
            mobileImage=None,
            icon="",
            style="plain",
            align="left",
            visible=True,
            background="",
            text="",
            **CROP,
        )
        | changes
    )


def component(kind):
    layout = {
        d: dict(
            width="auto",
            padding=-1,
            margin=0,
            columns=0,
            **({"height": 0} if kind in ("banner", "slideshow", "divider") else {}),
        )
        for d in DEVICES
    }
    base = {
        "kind": kind,
        "visible": True,
        "align": "center" if kind == "perks" else "left",
        "background": "",
        "layout": layout,
        "blocks": [],
    }
    copy = deepcopy(COPY.get(kind, {"heading": KINDS[kind], "description": ""}))
    if kind == "core":
        return base
    copy.pop("items", None)
    if kind == "banner":
        copy.update(bundled=False, clip=None, mobileClip=None)
    if kind == "video":
        copy.update(clip=None, embed="", image=None)
    if kind == "info":
        copy.update(mobileImage=None, **CROP)
    if kind == "slideshow":
        copy.update(interval=6)
    if kind in ("form", "newsletter"):
        copy["submit"] = "Send message" if kind == "form" else "Sign up"
    if kind in (
        "guides",
        "perks",
        "cards",
        "buttons",
        "featured",
        "collections",
        "faq",
        "slideshow",
    ):
        base["blocks"] = [block(title="New item")]
    return base | copy


def section(kind):
    """Neutral defaults for every inserted section."""
    s = component(kind)
    if "heading" in s:
        s["heading"] = KINDS[kind]
    for k in ("label", "accent", "description"):
        if k in s:
            s[k] = ""
    if kind == "banner":
        s["blocks"] = [block(label="Shop", link="/collections", style="accent")]
    if kind == "buttons":
        s["blocks"] = [block(label="Browse", link="/collections", style="solid")]
    if kind == "divider":
        s["heading"] = ""
    return s


# Editable drafts only. Bracketed decisions prevent accidental publication.
US_POLICY_DRAFTS = {
    "terms": """[[Identify the seller, support contact, effective date and governing terms.]]
Prices are in US dollars. Review the items, delivery charges, applicable sales tax and total before placing your order. Card entry takes place on the payment provider's hosted page.
You are responsible for complying with laws that apply to your purchase and delivery location. Availability depends on the product and destination. Give accurate information, including any requested age confirmation.
[[Explain order acceptance, cancellations, customer rights and how to resolve a dispute.]]""",
    "shipping": """We serve eligible US addresses. Enter your address at checkout to check available options and costs. We may decline delivery where a product or destination requires a service we cannot provide.
[[State where orders ship from, available services, dispatch times, expected transit times and delivery conditions.]]
Use the tracking link in your order confirmation to follow your order. Keep that link private.
[[Explain how to report a delay, damage or loss and how to request cancellation or a refund.]]""",
    "returns": """Contact us with your order number and the reason for your request before sending anything back. Wait for return instructions. Do not include payment details in a message.
[[Specify the return window, eligibility, exceptions, costs, contact method and procedure for damaged, incorrect or faulty goods.]]
[[Explain exchanges, inspection, refund method and timing, including any applicable customer rights.]]""",
    "privacy": """[[Name the business, effective date, privacy contact and applicable privacy rights.]]
We use account, order, contact and delivery information to operate the store, process purchases and respond to support requests. For orders requiring an age statement, we store the confirmed threshold with the order. We do not request a birth date.
We store carts on our server. A cookie identifies a guest cart for up to 30 days. Signing in combines it with your account cart. A separate session cookie keeps you signed in for up to 24 hours. This tab stores recently viewed product identifiers.
Our payment provider hosts card entry. Payment, email and delivery providers receive information needed for their services. Anyone with a tracking link can see items, totals and order status. Keep your link private.
You can unsubscribe from promotional emails and delete your account in your profile. We keep order, invoice and support records separately.
[[Describe actual providers, data uses, retention, backups, disclosures and how to exercise privacy choices.]]""",
}


def page_template(kind, us=False):
    parts = [section({"faq": "faq", "contact": "form"}.get(kind, "rich"))]
    parts[0]["heading"] = ""
    if us and kind in US_POLICY_DRAFTS:
        parts[0]["description"] = US_POLICY_DRAFTS[kind]
    if kind == "faq":
        parts[0]["blocks"] = []
    return {
        "type": kind,
        "title": PAGES[kind],
        "slug": kind,
        "status": "draft",
        "approved": False,
        "seoTitle": "",
        "seoDescription": "",
        "sections": parts,
    }


def shell(sample):
    header = [link("Shop"), link("Track order", "/tracking")]
    menus = [
        link("Track order", "/tracking"),
        link("Returns", "action:returns"),
        link("Contact", "action:support"),
    ]
    if sample:
        header[1:1] = [
            link("Compare", "action:compare"),
            link("Resources", "/#guides"),
            link("Find a store", "action:locations"),
        ]
        menus = [
            link(label, dst if dst.startswith("/") else "action:" + dst)
            for label, dst in (
                ("Track order", "/tracking"),
                ("Returns", "returns"),
                ("Product registration", "register"),
                ("Contact", "support"),
                ("Delivery areas", "shipping"),
                ("Find a store", "locations"),
                ("Partners", "partners"),
                ("Warranty request", "warranty"),
                ("About", "about"),
                ("Privacy", "privacy"),
            )
        ]
    return {
        "pages": [],
        "header": {
            "items": header,
            "layout": "spread",
            "sticky": False,
            "mobile": "inline" if sample else "drawer",
        },
        "announcement": {
            "visible": False,
            "rotate": False,
            "dismiss": False,
            "seconds": 6,
            "size": 14,
            "align": "center",
            "background": "#17235a",
            "text": "#ffffff",
            "items": [],
        },
        "footer": {
            "logo": None,
            "showLogo": True,
            "description": "Storefront demo. Nerf is a Hasbro trademark. Main catalog photos are credited to Hasbro. The banner image is illustrative."
            if sample
            else "",
            "contact": "",
            "copyright": "",
            "showDescription": True,
            "showContact": True,
            "showCopyright": True,
            "showMenus": True,
            "showSocial": True,
            "showNewsletter": False,
            "newsletter": "Newsletter",
            "showPayments": False,
            "columns": 3,
            "groups": [{"title": "", "items": menus, "visible": True}],
            "social": [],
        },
        "templates": {
            k: {"title": title, "description": "", "sections": [component("core")]}
            for k, title in (
                ("collection", "Shop"),
                ("product", ""),
                ("cart", "Your cart"),
                ("checkout", "Checkout"),
                ("account", "Your account"),
            )
        },
    }


def original():
    return upgrade(
        {
            "brand": {},
            "sections": [
                {"kind": kind, **deepcopy(values)}
                for kind, values in COPY.items()
                if kind != "info"
            ],
        }
    )


def upgrade(doc):
    """Read v1 snapshots without rewriting the original bytes or IDs."""
    if set(doc) != {"brand", "sections"}:
        defaults = shell(False)["templates"]
        doc["brand"].setdefault("labels", SHOP_LABELS.copy())
        # Retire only old sample headings. Leave merchant copy and stored versions intact.
        if doc["brand"].get("sample"):
            if doc["brand"].get("tagline") == "Nerf Blasters & Gear":
                doc["brand"]["tagline"] = ""
            if doc["templates"]["collection"]["title"] == "Shop Nerf toys":
                doc["templates"]["collection"]["title"] = "Shop"
            for item in doc["sections"]:
                if item["kind"] == "catalog" and item["heading"] == "Pick your blaster":
                    item["heading"] = "Shop"
        for key in ("checkout", "account"):
            doc["templates"].setdefault(key, defaults[key])
        for _, sections, _ in regions(doc):
            for item in sections:
                if item["kind"] == "banner":
                    item.setdefault("clip", None)
                    item.setdefault("mobileClip", None)
        return doc
    result = shell(True) | {"brand": deepcopy(BRAND) | doc["brand"], "sections": []}
    for old in doc["sections"]:
        kind = old["kind"]
        s = component(kind) | old
        items = s.pop("items", [])
        if kind == "perks":
            s["blocks"] = [
                block(title=t, icon=i, align="center")
                for t, i in zip(items, "◎↝↺◇", strict=True)
            ]
        if kind == "guides":
            s["blocks"] = [
                block(
                    title=items[2 * i],
                    description=items[2 * i + 1],
                    link="action:" + key,
                    style="panel",
                )
                for i, (key, _, _) in enumerate(GUIDES)
            ]
        if kind == "banner":
            s.update(
                bundled=True,
                blocks=[
                    block(
                        label="Shop blasters",
                        link="/collections?category=Blasters",
                        style="accent",
                    ),
                    block(label="Compare blasters", link="action:compare"),
                ],
            )
        result["sections"].append(s)
    return upgrade(result)


def starter():
    return shell(False) | {
        "brand": deepcopy(BRAND)
        | {
            "name": "Store",
            "tagline": "",
            "sample": False,
            "headingFont": "System",
            "primary": "#174f48",
            "secondary": "#dabd87",
            "footer": "#172c29",
            "text": "#142722",
        },
        "sections": [section("catalog") | {"heading": "Shop"}],
    }


def sequence(items, limit=40):
    check(
        isinstance(items, list) and len(items) <= limit,
        f"Use at most {limit} entries here.",
    )
    return items


def flag(value):
    check(type(value) is bool, "Expected an on/off setting.")


def align(value):
    check(value in ("left", "center", "right"), "Choose an alignment.")


def destination(value, optional=False):
    plain(
        value,
        750
        if isinstance(value, str) and value.startswith("/collections?category=")
        else 500,
        not optional,
    )
    if value == "" and optional:
        return
    check(
        value == value.strip() and not re.search(r'[\s"\\\x60<>\x00-\x1f\x7f]', value),
        "Remove spaces or unsafe characters from this link.",
    )
    if value in (
        "/",
        "/cart",
        "/collections",
        "/tracking",
        "/account",
        "/checkout",
        "/admin",
        "/#guides",
        "/collections#collection-search",
    ):
        return
    if value.startswith("action:"):
        check(value[7:] in ACTIONS + DEMO_ACTIONS, "Unsupported store action.")
        return
    if re.fullmatch(r"page:[a-z0-9-]{1,64}|/products/[a-z0-9-]{1,100}", value):
        return
    if re.fullmatch(
        r"/collections\?category=(?:[\w.!~*'()-]|%[0-9A-Fa-f]{2}|\+){1,240}", value
    ):
        plain(unquote(value), 240, True)
        return
    check(
        re.fullmatch(
            r"https://(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}(?::443)?(?:[/?#][^\s]*)?",
            value,
        )
        and not re.search(r"[\x00-\x1f\\]", unquote(value)),
        "Choose a supported destination or a complete HTTPS address.",
    )


def validate_links(items, depth=0):
    for item in sequence(items, 25):
        keys(item, link())
        plain(item["label"], 100, True)
        destination(item["link"], bool(item["children"]))
        check(item["device"] in ("all", "desktop", "mobile"))
        check(depth < 2 or not item["children"], "Menus support three levels.")
        validate_links(item["children"], depth + 1)


def crop(item):
    for k in ("x", "y"):
        number(item[k], 0, 100)
    number(item["zoom"], 100, 250)
    check(item["fit"] in ("cover", "contain"))


def validate_sections(items, template=False):
    cores = 0
    for s in sequence(items):
        check(isinstance(s, dict))
        kind = s.get("kind")
        check(isinstance(kind, str) and kind in KINDS, "Unknown section.")
        expected = component(kind)
        if "sync" in s:
            check(kind != "core", "Store controls cannot be shared.")
            plain(s["sync"], 80, True)
            expected["sync"] = ""
        keys(s, expected)
        if kind == "video":
            from .video import provider

            plain(s["embed"], 500)
            if s["embed"]:
                check(s["clip"] is None, "Choose an MP4 or a video link.")
                provider(s["embed"])
        if kind == "core":
            cores += 1
            check(
                s["visible"] and not s["blocks"],
                "Keep the essential store content visible.",
            )
        flag(s["visible"])
        align(s["align"])
        if s["background"] != "":
            colour(s["background"])
        for key in ("label", "heading", "accent", "description", "submit"):
            if key in s:
                plain(s[key], 1500 if key == "description" else 120, key == "submit")
        if kind == "info":
            check(s["imageSide"] in ("left", "right", "top", "bottom"))
        if kind in ("info", "banner"):
            crop(s)
        if kind == "banner":
            colour(s["overlay"])
            number(s["opacity"], 0, 100)
            flag(s["bundled"])
        if kind == "slideshow":
            number(s["interval"], 0, 60)
        for b in sequence(s["blocks"]):
            keys(b, block())
            plain(b["title"], 160)
            plain(b["description"], 1500)
            plain(b["icon"], 12)
            plain(b["label"], 100)
            destination(b["link"], True)
            check(b["style"] in ("plain", "panel", "solid", "accent", "outline"))
            for k in ("background", "text"):
                if b[k] != "":
                    colour(b[k])
            align(b["align"])
            flag(b["visible"])
            crop(b)
        keys(s["layout"], DEVICES)
        for d, l in s["layout"].items():
            keys(l, expected["layout"][d])
            check(l["width"] in ("auto", "full", "contained", "narrow"))
            number(l["padding"], -1, 160)
            number(l["margin"], 0, 160)
            number(l["columns"], 0, COLUMNS[kind])
            if "height" in l:
                number(l["height"], 0, 1000)
    check(
        cores == int(template),
        "A shop template must have one locked store content section.",
    )


def validate(doc):
    keys(doc, (*shell(False), "sections", "brand"))
    check(
        len(json.dumps(doc, ensure_ascii=False).encode("utf-8", "replace"))
        <= 1_500_000,
        "This design exceeds 1.5 MB.",
    )
    b = doc["brand"]
    keys(b, BRAND)
    plain(b["name"], 60, True)
    plain(b["tagline"], 120)
    keys(b["labels"], SHOP_LABELS)
    for label in b["labels"].values():
        plain(label, 80, True)
    for k in (
        "primary",
        "secondary",
        "background",
        "text",
        "header",
        "footer",
        "headerText",
        "footerText",
    ):
        if k not in ("headerText", "footerText") or b[k] != "":
            colour(b[k])
    for k in ("headingFont", "bodyFont"):
        check(isinstance(b[k], str) and b[k] in FONTS, "Select a supported font.")
    for k, low, high in (
        ("size", 12, 22),
        ("radius", 0, 32),
        ("spacing", 8, 32),
        ("headerHeight", 52, 128),
        ("width", 720, 1920),
        ("headingSize", 24, 80),
        ("borderWidth", 0, 6),
    ):
        number(b[k], low, high)
    align(b["footerAlign"])
    flag(b["sample"])
    check(
        b["button"] in ("solid", "outline", "pill")
        and b["border"] in ("solid", "dashed", "double", "none")
    )
    h = doc["header"]
    keys(h, ("items", "layout", "sticky", "mobile"))
    flag(h["sticky"])
    check(
        h["layout"] in ("spread", "center", "stacked")
        and h["mobile"] in ("inline", "drawer")
    )
    validate_links(h["items"])
    a = doc["announcement"]
    keys(a, shell(False)["announcement"])
    for k in ("visible", "rotate", "dismiss"):
        flag(a[k])
    number(a["seconds"], 3, 60)
    number(a["size"], 11, 28)
    align(a["align"])
    colour(a["background"])
    colour(a["text"])
    for item in sequence(a["items"], 12):
        keys(item, ("label", "link"))
        plain(item["label"], 240, True)
        destination(item["link"], True)
    f = doc["footer"]
    keys(f, shell(False)["footer"])
    for k in f:
        if k.startswith("show"):
            flag(f[k])
    number(f["columns"], 1, 6)
    for k in ("description", "copyright", "contact", "newsletter"):
        plain(f[k], 1500)
    validate_links(f["social"], 2)
    for item in f["social"]:
        check(item["link"].startswith("https://"), "Social profiles need HTTPS links.")
    for group in sequence(f["groups"], 12):
        keys(group, ("title", "visible", "items"))
        plain(group["title"], 120)
        flag(group["visible"])
        validate_links(group["items"])
    validate_sections(doc["sections"])
    templates = doc["templates"]
    required = set(shell(False)["templates"])
    check(isinstance(templates, dict) and required <= templates.keys())
    for name in templates.keys() - required:
        check(
            re.fullmatch(r"product:[a-z0-9-]{1,100}", name), "Unknown product template."
        )
    for key, tpl in templates.items():
        fields = ["title", "description", "sections"]
        if isinstance(tpl, dict) and "arrangement" in tpl:
            check(
                (key in ("product", "checkout") or key.startswith("product:"))
                and tpl["arrangement"] in ("default", "reverse", "stacked")
            )
            fields.append("arrangement")
        keys(tpl, fields)
        plain(tpl["title"], 120)
        plain(tpl["description"], 1500)
        validate_sections(tpl["sections"], True)
    ids: set[str] = set()
    slugs: set[str] = set()
    for page in sequence(doc["pages"], 80):
        keys(page, (*page_template("custom"), "id"))
        plain(page["id"], 64, True)
        plain(page["slug"], 80, True)
        slug = page["slug"]
        check(
            re.fullmatch(r"[a-z0-9-]+", page["id"]) and page["id"] not in ids,
            "Duplicate page identity.",
        )
        check(
            re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", slug)
            and slug not in slugs
            and slug not in RESERVED,
            "Choose a unique, non-reserved lowercase page slug.",
        )
        slugs.add(slug)
        ids.add(page["id"])
        plain(page["title"], 120, True)
        plain(page["seoTitle"], 120)
        plain(page["seoDescription"], 300)
        flag(page["approved"])
        check(
            isinstance(page["type"], str)
            and page["type"] in PAGES
            and page["status"] in ("draft", "published", "archived")
        )
        validate_sections(page["sections"])
    synced: dict[str, dict] = {}
    for _, sections, _ in regions(doc):
        for item in sections:
            if name := item.get("sync"):
                check(
                    synced.setdefault(name, item) == item,
                    "Linked sections differ. Unlink the section or publish the synchronized design together.",
                )
    for _, image, _ in references(doc):
        keys(image, ("id", "alt"))
        number(image["id"])
        plain(image["alt"], 240)


def regions(doc):
    yield "Home", doc["sections"], True
    for name, tpl in doc["templates"].items():
        yield name, tpl["sections"], True
    for p in doc["pages"]:
        yield "Page " + p["slug"], p["sections"], p["status"] == "published"


def references(doc):
    for name in ("logo", "mobileLogo", "favicon"):
        if doc["brand"][name] is not None:
            yield name, doc["brand"][name], True
    f = doc["footer"]
    if f["logo"] is not None:
        yield "footer logo", f["logo"], f["showLogo"]
    for region, items, active in regions(doc):
        for i, s in enumerate(items):
            for j, b in enumerate([s, *s["blocks"]]):
                for name in ("image", "mobileImage", "clip", "mobileClip"):
                    if b.get(name) is not None:
                        yield (
                            f"{region} / {i + 1}. {s['kind']} / {j} / {name}",
                            b[name],
                            active and s["visible"] and b["visible"],
                        )
