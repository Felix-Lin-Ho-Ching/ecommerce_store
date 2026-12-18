"""Render a validated snapshot. The same template and CSS serve preview and demo."""

import json
import re
from html import escape
from pathlib import Path
from string import Template

from .content import BRAND, COPY, FONTS, POLICY, check, shell
from .video import provider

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
    "core": ":is(.grid,.shop-columns)",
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
        "max": f"{brand['width']}px",
        "heading-size": f"{brand['headingSize']}px",
        "stroke": f"{brand['borderWidth']}px {brand['border']} var(--line)",
    }
    for key in ("primary", "secondary", "header", "footer"):
        if brand[key] != BRAND[key]:
            values["on-" + key] = contrast(brand[key])
    for key in ("header", "footer"):
        if brand[key + "Text"]:
            values["on-" + key] = brand[key + "Text"]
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
            "contained": "min(var(--max), 94%)",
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
    if columns := layout["columns"]:
        rules.append(
            f"{selector} {GRIDS.get(kind, '.theme-grid')}{{display:grid;grid-template-columns:repeat({columns},minmax(0,1fr))}}"
        )
    if layout.get("height"):
        rules.append(f"{selector}{{min-height:{layout['height']}px}}")
    return "".join(rules)


def styles(section, index):
    # Only numbers, hex colours and fixed enumerations reach a style context.
    kind = section["kind"]
    selector = f'main#main-content [data-block="{index}"]'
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
            rules.append(f"{selector} :is(.intro,h1,h2){{margin-inline:{margin}}}")
        if (
            not section["bundled"]
            or section["image"]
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
            or section["clip"]
            or section["mobileClip"]
            or any(section[k] != COPY[kind][k] for k in ("fit", "x", "y", "zoom"))
        ):
            point = f"{section['x']}% {section['y']}%"
            rules.append(
                f"{selector} :is(.hero-photo img,.hero-video){{object-fit:{section['fit']};object-position:{point};"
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


def picture(item, cls="theme-photo", fallback="", keys=("image", "mobileImage")):
    desktop, mobile = (item[k] for k in keys)
    bundled = item.get("bundled") and not desktop
    if not (desktop or mobile or bundled):
        return ""
    source = (
        f'<source media="(max-width: 660px)" srcset="{url(mobile)}" data-alt="{escape(mobile["alt"] or fallback)}" />'
        if mobile
        else ""
    )
    image = (
        '<img src="/hero.webp" alt="" />'
        if bundled
        else image_tag(desktop or mobile, fallback)
    )
    return f'<picture class="{cls}">{source}{image}</picture>'


def rich(value):
    # Limited formatting only. No raw HTML, attributes or arbitrary embeds.
    lines = []
    listing = False
    for text in escape(value).splitlines():
        line = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
        line = re.sub(r"_([^_]+)_", r"<em>\1</em>", line)
        bullet = line.startswith("- ")
        if listing != bullet:
            lines.append("<ul>" if bullet else "</ul>")
            listing = bullet
        lines.append(f"<li>{line[2:]}</li>" if bullet else f"<p>{line}</p>")
    return "".join(lines) + ("</ul>" if listing else "")


def destination(target, body, pages, cls=""):
    if target.startswith("page:"):
        target = pages.get(target[5:], "")
    if not target:
        return body
    style = f' class="{cls}"' if cls else ""
    if target.startswith("action:"):
        return f'<button type="button"{style} data-view="{escape(target[7:])}">{body}</button>'
    return f'<a{style} href="{escape(target)}">{body}</a>'


def menu(items, pages):
    html = ""
    for item in items:
        if item["link"] in ("/admin", "action:staff"):
            continue
        label = escape(item["label"])
        link = destination(item["link"], label, pages)
        if item["children"]:
            link = f'<details><summary>{label}</summary><div class="submenu">{link if item["link"] else ""}{menu(item["children"], pages)}</div></details>'
        if item["device"] != "all":
            link = f'<div class="only-{item["device"]}">{link}</div>'
        html += link
    return html


def rotate(items, seconds, label):
    if len(items) < 2:
        return "".join(items)
    slides = "".join(
        f"<div data-slide {'' if i == 0 else 'hidden'}>{item}</div>"
        for i, item in enumerate(items)
    )
    pause = '<button type="button" data-step="pause">Pause</button>' if seconds else ""
    return f'<div class="rotation" data-cycle="{seconds}" role="group" aria-label="{label}">{slides}<div class="controls"><button type="button" aria-label="Previous" data-step="-1">‹</button>{pause}<button type="button" aria-label="Next" data-step="1">›</button></div></div>'


def announce(a, pages):
    if not a["visible"] or not a["items"]:
        return ""
    items = [destination(x["link"], escape(x["label"]), pages) for x in a["items"]]
    dismiss = (
        '<button type="button" aria-label="Dismiss announcement" data-dismiss>×</button>'
        if a["dismiss"]
        else ""
    )
    return f'<div class="bulletin">{rotate(items, a["seconds"] if a["rotate"] else 0, "Announcements")}{dismiss}</div>'


def form(contact=False, label="Sign up", ident=""):
    kind = "support" if contact else "subscribe"
    email_id = 'id="subscribeEmail"' if ident else ""
    extra = (
        '<label>Message<textarea name="detail" rows="5" maxlength="1000" required></textarea></label>'
        if contact
        else ""
    )
    return f'<form {ident} class="{"panel-form" if contact else "signup"}" data-form="{kind}" method="post" action="/api/{kind}"><label><span class="sr-only">Email</span><input {email_id} name="email" type="email" autocomplete="email" required placeholder="Email address" /></label>{extra}<button class="button orange" type="submit">{escape(label)} →</button><output></output></form>'


def footer(doc, wordmark, pages):
    f = doc["footer"]
    parts = []
    if f["showLogo"]:
        logo = image_tag(f["logo"], doc["brand"]["name"]) if f["logo"] else wordmark
        parts.append(f'<a class="logo" href="/">{logo}</a>')
    for k in ("description", "contact"):
        if f["show" + k.title()] and f[k]:
            parts.append(f'<p class="block-copy">{escape(f[k])}</p>')
    if f["showMenus"]:
        groups = []
        for group in f["groups"]:
            if group["visible"]:
                title = (
                    f"<strong>{escape(group['title'])}</strong>"
                    if group["title"]
                    else ""
                )
                groups.append(
                    f'<div>{title}<div class="foot-links">{menu(group["items"], pages)}</div></div>'
                )
        if groups:
            parts.append(
                '<nav class="foot-groups" aria-label="Footer">'
                + "".join(groups)
                + "</nav>"
            )
    if f["showSocial"] and f["social"]:
        parts.append('<nav aria-label="Social">' + menu(f["social"], pages) + "</nav>")
    if f["showNewsletter"]:
        parts.append(
            f'<div class="foot-signup"><strong>{escape(f["newsletter"])}</strong>{form()}</div>'
        )
    if f["showPayments"]:
        parts.append(
            "<p>Demo checkout</p>"
            if doc.get("demo")
            else "<p>Secure hosted card checkout</p>"
        )
    policies = "".join(
        destination(pages[p["id"]], escape(p["title"]), pages)
        for p in doc["pages"]
        if p["id"] in pages and p["type"] in POLICY
    )
    if policies:
        parts.append(f'<nav aria-label="Policies">{policies}</nav>')
    if f["showCopyright"] and f["copyright"]:
        parts.append(f"<p>{escape(f['copyright'])}</p>")
    return "".join(parts)


def block_html(b, kind, pages, index):
    target = b["link"]
    icon = f'<span aria-hidden="true">{escape(b["icon"])}</span> ' if b["icon"] else ""
    title = icon + (f"<b>{escape(b['title'])}</b>" if b["title"] else "")
    description = (
        f'<span class="block-copy">{escape(b["description"])}</span>'
        if b["description"]
        else ""
    )
    label = escape(b["label"])
    style = {
        "solid": "button",
        "accent": "button orange",
        "outline": "button outlined",
        "plain": "hero-secondary" if kind == "banner" else "",
        "panel": "",
    }[b["style"]]
    content = picture(b) + title + description
    if kind == "featured" and target.startswith("/products/"):
        content += f'<div data-featured="{escape(target[10:])}"></div>'
    if kind == "faq":
        content = f"<details><summary>{title or 'Details'}</summary>{picture(b)}{rich(b['description'])}{destination(target, label or ('Learn more' if target else ''), pages, style)}</details>"
    elif label:
        content += destination(target, label, pages, style)
    elif kind != "featured":
        content = destination(
            target, content or ("Learn more" if target else ""), pages, style
        )
    return f'<div data-item="{index}" class="theme-item {b["style"]}">{content}</div>'


def hero_media(s):
    clip = s["clip"] or s["mobileClip"]
    if not clip:
        return picture(s, "hero-photo")
    mobile = s["mobileClip"] or clip
    fallback = picture(
        {
            "image": s["image"] or clip,
            "mobileImage": s["mobileImage"] or s["mobileClip"],
        },
        "hero-photo",
    )
    return (
        fallback
        + f'<video class="hero-video" muted loop playsinline preload="none" aria-hidden="true" '
        f'data-desktop="/cms-media/{clip["id"]}.mp4" data-mobile="/cms-media/{mobile["id"]}.mp4"></video>'
        '<button type="button" class="hero-play" hidden>Play background video</button>'
    )


def video_player(s):
    label = escape(s["heading"] or (s["clip"] or {}).get("alt") or "Video")
    if s["embed"]:
        name, link = provider(s["embed"])
        cover = image_tag(s["image"]) if s["image"] else ""
        return (
            f'<div class="store-player"><button type="button" data-embed="{link}" data-title="{label}">'
            f"{cover}<span>Load video from {name}</span></button></div>"
        )
    if clip := s["clip"]:
        return (
            f'<video class="store-player" aria-label="{label}" controls playsinline preload="metadata" '
            f'poster="{url(s["image"] or clip)}" src="/cms-media/{clip["id"]}.mp4"></video>'
        )
    return "<p>Select an MP4 or enter a video link.</p>"


def fragment(s, i, seen, pages, primary, core):
    kind = s["kind"]
    attr = f'data-block="{i}"'
    if kind == "core":
        return f"<div {attr}>{core}</div>"
    first = kind not in seen
    seen.add(kind)
    blocks = [
        block_html(b, kind, pages, j) for j, b in enumerate(s["blocks"]) if b["visible"]
    ]
    items = "".join(blocks)
    values = {k: escape(v) for k, v in s.items() if isinstance(v, str)}
    summary = (
        f'<p class="block-copy">{values["description"]}</p>'
        if values.get("description")
        else ""
    )
    if kind == "banner":
        values.update(tag="h1" if primary else "h2", picture=hero_media(s))
        if values["accent"]:
            values["accent"] = f"<br /><em>{values['accent']}</em>"
    if kind == "info":
        values["picture"] = picture(s)
    if kind == "newsletter":
        values["form"] = form(
            label=s["submit"], ident='id="subscribe"' if first else ""
        )
    if kind == "catalog":
        values.update(
            anchor='id="shop"' if first else "", grid='id="products"' if first else ""
        )
    if kind == "guides":
        values.update(anchor='id="guides"' if first else "")
    if kind in TEMPLATES:
        return TEMPLATES[kind].substitute(values, index=i, summary=summary, items=items)
    title = f"<h2>{values['heading']}</h2>" if values["heading"] else ""
    body = rich(s["description"])
    if kind == "slideshow":
        body += rotate(blocks, s["interval"], "Slideshow")
    else:
        if kind == "video":
            body += video_player(s)
        if kind == "form":
            body += form(True, s["submit"])
        if kind == "divider":
            body += "<hr />"
        body += f'<div class="theme-grid">{items}</div>'
    return f'<div {attr} class="theme-section theme-{kind}"><div class="wrap">{title}{body}</div></div>'


def item_css(s, i):
    css = ""
    parent = f'main [data-block="{i}"]'
    for j, b in enumerate(s["blocks"]):
        if not b["visible"]:
            continue
        target = f'{parent} [data-item="{j}"]'
        css += f"{target}{{text-align:{b['align']};"
        if b["background"]:
            css += f"background:{b['background']};"
        if b["text"]:
            css += f"color:{b['text']};"
        css += "}"
    for j, item in enumerate([s, *s["blocks"]]):
        if item.get("image") or item.get("mobileImage"):
            target = parent + (f' [data-item="{j - 1}"]' if j else " .info-grid >")
            pos = f"{item['x']}% {item['y']}%"
            css += f"{target} .theme-photo img{{object-fit:{item['fit']};object-position:{pos};transform:scale({item['zoom'] / 100});transform-origin:{pos}}}"
    return css


def storefront(html, doc, nonce, preview=False, view="home", demo=True):
    brand = doc["brand"]
    labels = {key: escape(value) for key, value in brand["labels"].items()}
    name = escape(brand["name"])
    sample = demo and brand["sample"]
    wordmark = picture(brand, "brand-photo", brand["name"], ("logo", "mobileLogo")) or (
        'FOAM<span>FIELD</span><b aria-hidden="true">✦</b>'
        if sample and brand["name"] == BRAND["name"]
        else name
    )
    icon = (
        f'<link rel="icon" href="{url(brand["favicon"])}" />'
        if brand["favicon"]
        else ""
    )
    if '<body class="admin">' in html:
        return (
            html.replace("Store Admin", name + " Admin")
            .replace("<!-- wordmark -->", wordmark)
            .replace('<body class="admin">', f'<body class="admin" data-site="{name}">')
            .replace("</head>", icon + "</head>")
        )
    pages = {
        p["id"]: "/pages/" + p["slug"]
        for p in doc["pages"]
        if p["status"] == "published"
    }
    sections = []
    intro = ""
    core = '<div class="wrap shop-page"><p>Loading…</p></div>'
    if view == "home":
        sections = doc["sections"]
    elif view.startswith("page:"):
        page = next((p for p in doc["pages"] if p["id"] == view[5:]), None)
        check(page and (preview or page["id"] in pages), "Page not found.", 404)
        assert page is not None
        sections = page["sections"]
        intro = f'<h1 class="wrap page-title">{escape(page["title"])}</h1>'
    elif view in doc["templates"]:
        if preview:
            html = html.replace(
                "</head>", '<link rel="stylesheet" href="/shop.css" /></head>'
            )
        template = doc["templates"][view]
        sections = template["sections"]
        base = view.split(":")[0]
        title = escape(template["title"] or shell(False)["templates"][base]["title"])
        arrangement = template.get("arrangement", "default")
        description = rich(template["description"])
        heading = f"<h2>{title}</h2>" if title and base == "product" else ""
        mount = "<p>Loading…</p>"
        if preview:
            if view in ("account", "checkout"):
                fields = (
                    ("Full name", "Email", "Delivery address")
                    if view == "checkout"
                    else ("Email", "Password")
                )
                form_fields = "".join(
                    f'<label>{k}<input class="field" disabled></label>' for k in fields
                )
                action = labels["review"] if view == "checkout" else "Sign in"
                side = (
                    '<aside class="shop-box shop-side"><h2>Order summary</h2></aside>'
                    if view == "checkout"
                    else ""
                )
                mount = f'<h1>{title}</h1><div class="shop-columns"><div class="shop-box panel-form">{form_fields}<button class="button" disabled>{action}</button></div>{side}</div>'
            elif view == "cart":
                mount = f'<h1>{title}</h1><p>{labels["empty"]}</p><a href="/collections" class="button">{labels["continue"]}</a>'
            else:
                mount = (
                    f'<h1>{title}</h1><div class="grid" data-product-grid></div>'
                    if view == "collection"
                    else f'<div data-example-product="{escape(view.partition(":")[2])}"></div>'
                )
        core = f'<div class="wrap shop-page" data-title="{title}" data-arrangement="{arrangement}">{heading}{description}<div id="commerce">{mount}</div></div>'
    else:
        check(view == "status", "Unknown template.")
        intro = core
    visible = [(i, s) for i, s in enumerate(sections) if s["visible"]]
    if not demo:
        # Legacy drafts retain their text, but their sample artwork is never served live.
        visible = [
            (i, {**s, "bundled": False} if s.get("bundled") else s) for i, s in visible
        ]
    primary = (
        next(
            (
                i
                for i, s in visible
                if s["kind"] == "banner" and (s["heading"] or s["accent"])
            ),
            None,
        )
        if view == "home"
        else None
    )
    if view == "home" and primary is None:
        intro = f'<h1 class="sr-only">{name}</h1>'
    seen: set[str] = set()
    main = intro + "".join(
        fragment(s, i, seen, pages, i == primary, core) for i, s in visible
    )
    css = tokens(brand) + "".join(styles(s, i) + item_css(s, i) for i, s in visible)
    a = doc["announcement"]
    css += f".bulletin{{background:{a['background']};color:{a['text']};text-align:{a['align']};font-size:{a['size']}px}}"
    css += f".foot-groups{{--groups:{doc['footer']['columns']}}}"
    h = doc["header"]
    layout = h["layout"] + (" sticky" if h["sticky"] else "")
    navigation = menu(h["items"], pages)
    if h["mobile"] == "drawer":
        navigation = f'<div class="only-desktop menu-wide">{navigation}</div><details class="only-mobile compact-menu"><summary><span aria-hidden="true">☰</span> Menu</summary><div class="submenu">{navigation}</div></details>'
    if (
        demo
        and sample
        and not any(s["kind"] == "guides" and s["visible"] for s in doc["sections"])
    ):
        navigation = navigation.replace(
            '<a href="/#guides">Resources</a>',
            '<button type="button" data-view="resources">Resources</button>',
        )
    notice = (
        '<div class="announcement">Storefront demo <span aria-hidden="true">✦</span> Sample prices and delivery areas</div>'
        if demo
        else ""
    )
    if doc["templates"]["account"] != shell(False)["templates"]["account"]:
        html = html.replace(
            'aria-label="Account" data-view="account"',
            'aria-label="Account" data-view="account-page"',
        )
    if preview:
        html = re.sub(r"<script [^>]*></script>", "", html)
    elif sample:
        html = html.replace(
            "</head>", '<script defer src="/sample.js"></script></head>'
        )
    body = (
        f'<body data-site="{name}" data-buttons="{brand["button"]}" data-labels="{escape(json.dumps(brand["labels"]))}"'
        + (" data-sample" if sample else "")
        + (" inert" if preview else "")
        + ">"
    )
    title = name + (" | " + escape(brand["tagline"]) if brand["tagline"] else "")
    return (
        html.replace("<title>Store</title>", f"<title>{title}</title>")
        .replace('content="#10183f"', f'content="{brand["text"]}"')
        .replace("<!-- store-announcement -->", notice + announce(a, pages))
        .replace("<!-- header-layout -->", layout)
        .replace("<!-- navigation -->", f'<nav aria-label="Main">{navigation}</nav>')
        .replace(
            "<!-- footer-content -->", footer(doc | {"demo": demo}, wordmark, pages)
        )
        .replace("<!-- wordmark -->", wordmark)
        .replace(
            "<!-- home -->", "\n".join(line.rstrip() for line in main.splitlines())
        )
        .replace("<!-- commerce -->", main)
        .replace("<body>", body)
        .replace(
            "</head>",
            f'{icon}<link rel="stylesheet" href="/theme.css" /><style nonce="{nonce}">{css}</style></head>',
        )
    )
