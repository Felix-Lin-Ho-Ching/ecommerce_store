"""Render a validated snapshot. The same template and CSS serve preview and demo."""

from html import escape
from pathlib import Path
from string import Template

from .content import BRAND, COPY, FONTS, GUIDES

HOME = Path(__file__).resolve().parents[1] / "templates" / "home"
TEMPLATES = {
    kind: Template((HOME / f"{kind}.html").read_text(encoding="utf-8")) for kind in COPY
}
BREAKPOINTS = {
    "desktop": "(width > 950px)",
    "tablet": "(660px < width <= 950px)",
    "mobile": "(width <= 660px)",
}
GRIDS = {
    "info": ".info-grid:has(img)",
    "catalog": ".grid",
    "perks": ".perk-row",
    "guides": ".guide-grid",
    "newsletter": ".wrap",
}


def url(image):
    return f"/cms-media/{image['id']}.webp"


def image_tag(image, fallback=""):
    return f'<img src="{url(image)}" alt="{escape(image["alt"] or fallback)}" />'


def fragment(section, index):
    kind = section["kind"]
    values = {k: escape(v) for k, v in section.items() if isinstance(v, str)}
    values["summary"] = (
        f'<p class="block-copy">{values["description"]}</p>'
        if values.get("description")
        else ""
    )
    if kind == "banner":
        mobile = section["mobileImage"]
        desktop = section["image"]
        source = (
            f'<source media="(max-width: 660px)" srcset="{url(mobile)}" data-alt="{escape(mobile["alt"])}" />'
            if mobile
            else ""
        )
        photo = image_tag(desktop) if desktop else '<img src="/hero.webp" alt="" />'
        values["picture"] = f'<picture class="hero-photo">{source}{photo}</picture>'
        if values["accent"]:
            values["accent"] = f"<br /><em>{values['accent']}</em>"
    if kind == "info":
        values["picture"] = image_tag(section["image"]) if section["image"] else ""
    if kind == "perks":
        values["items"] = "".join(
            f'<div><span aria-hidden="true">{icon}</span> {escape(text)}</div>'
            for icon, text in zip("◎↝↺◇", section["items"], strict=True)
        )
    if kind == "guides":
        items = [escape(text) for text in section["items"]]
        values["items"] = "".join(
            f'<button type="button" data-view="{view}"><b>{items[2 * i]}</b><span>{items[2 * i + 1]} →</span></button>'
            for i, (view, _, _) in enumerate(GUIDES)
        )
    result = TEMPLATES[kind].substitute(values, index=index)
    return "\n".join(line.rstrip() for line in result.splitlines()) + "\n"


def contrast(colour):
    def linear(value):
        ratio = int(value, 16) / 255
        return ratio / 12.92 if ratio <= 0.04045 else ((ratio + 0.055) / 1.055) ** 2.4

    light = sum(
        weight * linear(colour[i : i + 2])
        for i, weight in ((1, 0.2126), (3, 0.7152), (5, 0.0722))
    )
    return "#10183f" if light > 0.21 else "#ffffff"


def tokens(brand):
    values = {
        "blue": brand["primary"],
        "orange": brand["secondary"],
        "ink": brand["text"],
        "surface": brand["background"],
        "header": brand["header"],
        "header-height": f"{brand['headerHeight']}px",
        "footer": brand["footer"],
        "footer-align": brand["footerAlign"],
        "heading": FONTS[brand["headingFont"]],
        "body": FONTS[brand["bodyFont"]],
        "size": f"{brand['size']}px",
        "radius": f"{brand['radius']}px",
        "space": f"{brand['spacing']}px",
    }
    for key in ("primary", "secondary", "header", "footer"):
        if brand[key] != BRAND[key]:
            values["on-" + key] = contrast(brand[key])
    if brand["secondary"] != BRAND["secondary"]:
        values["accent"] = brand["secondary"]
    return (
        ":root{" + "".join(f"--{key}:{value};" for key, value in values.items()) + "}"
    )


def responsive(selector, kind, layout):
    rules = []
    if layout["width"] != "auto":
        width = {
            "full": "100%",
            "contained": "min(1280px, 94%)",
            "narrow": "min(800px, 92%)",
        }[layout["width"]]
        rules.append(f"{selector}{{width:{width};margin-inline:auto}}")
        if layout["width"] == "full" and kind != "catalog":
            rules.append(f"{selector} .wrap{{width:calc(100% - 2 * var(--space))}}")
    if layout["padding"] >= 0:
        target = {"banner": " .hero-content", "perks": " .perk-row"}.get(kind, "")
        rules.append(f"{selector}{target}{{padding-block:{layout['padding']}px}}")
    if layout["margin"]:
        rules.append(f"{selector}{{margin-block:{layout['margin']}px}}")
    if kind in GRIDS and (columns := layout["columns"]):
        rules.append(
            f"{selector} {GRIDS[kind]}{{display:grid;grid-template-columns:repeat({columns},minmax(0,1fr))}}"
        )
    if layout.get("height"):
        rules.append(f"{selector}{{min-height:{layout['height']}px}}")
    return "".join(rules)


def styles(section, index):
    # Only numbers, hex colours and fixed enumerations reach a style context.
    kind = section["kind"]
    selector = f'main [data-block="{index}"]'
    align = section["align"]
    rules = [f"{selector}{{text-align:{align}}}"]
    if background := section["background"]:
        rules.append(f"{selector}{{background:{background}}}")
    if kind == "banner":
        position = {"center": "center", "left": "flex-start", "right": "flex-end"}[
            align
        ]
        rules.append(f"{selector} .hero-links{{justify-content:{position}}}")
        if align != "left":
            margin = "auto" if align == "center" else "auto 0"
            rules.append(f"{selector} .intro{{margin-inline:{margin}}}")
        if (
            section["image"]
            or section["mobileImage"]
            or section["opacity"]
            or align != "left"
        ):
            rules.append(
                f"{selector} .hero-photo{{inset:0;background:transparent}}"
                f"{selector}::after{{background:{section['overlay']};opacity:{section['opacity'] / 100}}}"
            )
        if (
            section["image"]
            or section["mobileImage"]
            or any(section[k] != COPY[kind][k] for k in ("fit", "x", "y", "zoom"))
        ):
            point = f"{section['x']}% {section['y']}%"
            rules.append(
                f"{selector} .hero-photo img{{object-fit:{section['fit']};object-position:{point};"
                f"transform:scale({section['zoom'] / 100});transform-origin:{point}}}"
            )
    elif kind == "catalog" and align != "left":
        rules.append(
            f"{selector} .section-head{{flex-direction:column;align-items:"
            + ("center" if align == "center" else "flex-end")
            + "}"
        )
    elif kind == "guides":
        rules.append(f"{selector} .guide-grid button{{text-align:{align}}}")
    for device, query in BREAKPOINTS.items():
        if css := responsive(selector, kind, section["layout"][device]):
            rules.append(f"@media {query}{{{css}}}")
    return "".join(rules)


def storefront(html, doc, nonce, preview=False):
    brand = doc["brand"]
    name = escape(brand["name"])
    wordmark = (
        'FOAM<span>FIELD</span><b aria-hidden="true">✦</b>'
        if brand["name"] == BRAND["name"]
        else name
    )
    if brand["logo"]:
        wordmark = image_tag(brand["logo"], brand["name"])
    icon = (
        f'<link rel="icon" href="{url(brand["favicon"])}" />'
        if brand["favicon"]
        else ""
    )
    visible = [(i, s) for i, s in enumerate(doc["sections"]) if s["visible"]]
    kinds = {s["kind"] for _, s in visible}
    if "guides" not in kinds:
        html = html.replace(
            '<a href="/#guides">Resources</a>',
            '<button type="button" data-view="resources">Resources</button>',
        )
    if preview:
        html = html.replace('<script defer src="/app.js"></script>', "")
    body = f'<body data-site="{name}"' + (" inert" if preview else "") + ">"
    css = tokens(brand)
    if "<!-- home -->" in html:
        css += "".join(styles(s, i) for i, s in visible)
        sections = "".join(fragment(s, i) for i, s in visible)
        if "banner" not in kinds:
            sections = f'<h1 class="sr-only">{name}</h1>' + sections
        html = html.replace("<!-- home -->", sections)
    return (
        html.replace("<title>Foam Field |", f"<title>{name} |")
        .replace("Foam Field storefront demo.", f"{name} storefront demo.")
        .replace('content="#10183f"', f'content="{brand["text"]}"')
        .replace("<!-- wordmark -->", wordmark)
        .replace("<body>", body)
        .replace("</head>", f'{icon}<style nonce="{nonce}">{css}</style></head>')
    )
