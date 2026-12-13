"""The entire editor vocabulary. Only fixed components and typed values cross this boundary."""

import re

DEVICES = ("desktop", "tablet", "mobile")
FONTS = {
    "DM Sans": "'DM Sans', sans-serif",
    "Barlow Condensed": "'Barlow Condensed', sans-serif",
    "System": "system-ui, sans-serif",
    "Georgia": "Georgia, serif",
    "Arial": "Arial, sans-serif",
}
BRAND = {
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
        "heading": "Pick your blaster",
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


def component(kind):
    layout = {
        device: dict(
            width="auto",
            padding=-1,
            margin=0,
            columns=0,
            **({"height": 0} if kind == "banner" else {}),
        )
        for device in DEVICES
    }
    return dict(
        kind=kind,
        visible=True,
        align="center" if kind == "perks" else "left",
        background="",
        layout=layout,
        **COPY[kind],
    )


def original():
    return {
        "brand": BRAND,
        "sections": [component(kind) for kind in COPY if kind != "info"],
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


def validate(doc):
    keys(doc, ("brand", "sections"))
    brand = doc["brand"]
    keys(brand, BRAND)
    plain(brand["name"], 60, True)
    for name in ("primary", "secondary", "background", "text", "header", "footer"):
        colour(brand[name])
    for name in ("headingFont", "bodyFont"):
        check(
            isinstance(brand[name], str) and brand[name] in FONTS,
            "Select a supported font.",
        )
    number(brand["size"], 12, 22)
    number(brand["radius"], 0, 32)
    number(brand["spacing"], 8, 32)
    number(brand["headerHeight"], 52, 128)
    check(brand["footerAlign"] in ("left", "center", "right"))
    sections = doc["sections"]
    check(
        isinstance(sections, list) and 5 <= len(sections) <= 25,
        "Use up to 20 information sections.",
    )
    required = set(COPY) - {"info"}
    for section in sections:
        check(isinstance(section, dict))
        kind = section.get("kind")
        check(isinstance(kind, str) and kind in COPY, "Unknown component.")
        if kind != "info":
            check(kind in required, "Each built-in component must appear once.")
            required.remove(kind)
        expected = component(kind)
        keys(section, expected)
        check(
            type(section["visible"]) is bool
            and section["align"] in ("left", "center", "right")
        )
        if section["background"] != "":
            colour(section["background"])
        for name in ("label", "heading", "accent", "description"):
            if name in section:
                plain(
                    section[name],
                    1500 if name == "description" else 120,
                    name == "heading",
                )
        if "items" in section:
            items = section["items"]
            check(isinstance(items, list) and len(items) == len(COPY[kind]["items"]))
            for item in items:
                plain(item, 100, True)
        if kind == "info":
            check(section["imageSide"] in ("left", "right", "top", "bottom"))
        if kind == "banner":
            colour(section["overlay"])
            for name in ("opacity", "x", "y"):
                number(section[name], 0, 100)
            number(section["zoom"], 100, 250)
            check(section["fit"] in ("cover", "contain"))
        keys(section["layout"], DEVICES)
        for settings in section["layout"].values():
            keys(settings, expected["layout"]["desktop"])
            check(settings["width"] in ("auto", "full", "contained", "narrow"))
            number(settings["padding"], -1, 160)
            number(settings["margin"], 0, 160)
            number(settings["columns"], 0, COLUMNS[kind])
            if kind == "banner":
                number(settings["height"], 0, 1000)
    check(not required, "Use visibility to hide a built-in component.")
    for _, image, _ in references(doc):
        keys(image, ("id", "alt"))
        number(image["id"])
        plain(image["alt"], 240)


def references(doc):
    """Capture alt text per placement so library edits cannot change a saved page."""
    for name in ("logo", "favicon"):
        if doc["brand"][name] is not None:
            yield name, doc["brand"][name], True
    for index, section in enumerate(doc["sections"], 1):
        for name in ("image", "mobileImage"):
            if section.get(name) is not None:
                yield (
                    f"{index}. {section['kind']} / {name}",
                    section[name],
                    section["visible"],
                )
