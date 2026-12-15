"""HTTP and migration checks with synthetic, mode-bound production databases."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch

from checks.cms_checks import META, fixture
from checks.publishing_demo import legacy, settings
from checks.security_checks import StorefrontFixture
from cms import content


class PublicationChecks(StorefrontFixture):
    def setUp(self):
        self.path = self.directory / (self._testMethodName + ".db")
        self.env_live = settings(self.directory)
        self.restart()
        for key, value in {
            "DEMO": False,
            "DB_PATH": self.path,
            "BASE": self.env_live["PUBLIC_URL"],
            "SITE_URL": self.env_live["PUBLIC_URL"],
        }.items():
            self.enterContext(patch.object(self.app, key, value))
        self.admin = self.login()
        self.db = self.enterContext(closing(self.app.connect()))
        self.state = self.get()
        self.doc = self.state["document"]

    def restart(self):
        result = self.import_demo(self.path, **self.env_live)
        self.assertEqual(result.returncode, 0, result.stderr)

    def login(self, role="ADMIN"):
        return self.sign_in(
            self.env_live[role + "_EMAIL"], self.env_live[role + "_PASSWORD"]
        )

    def get(self):
        code, _, data = self.request("/api/cms", cookie=self.admin)
        self.assertEqual(code, 200)
        return json.loads(data)

    def post(self, action, status=200, **fields):
        code, headers, data = self.request(
            "/api/cms",
            {
                "action": action,
                **({} if action == "compare" else {"revision": self.state["revision"]}),
                **fields,
            },
            cookie=self.admin,
        )
        self.assertEqual(code, status, data[:220])
        self.assertEqual(headers["cache-control"], "no-store")
        response = json.loads(data)
        if "draft" in response:
            self.state = response
        return response

    def html(self, path="/", status=200):
        code, headers, data = self.request(path)
        self.assertEqual(code, status, data[:220])
        self.assertEqual(headers["cache-control"], "no-store")
        return data.decode()

    def save(self):
        self.post("save", document=self.doc)

    def publish(self, version=None):
        version = version or self.state["draft"]
        result = self.post("prepare", version=version)
        self.assertNotIn("<script", result["html"])
        self.post(
            "publish",
            version=version,
            token=result["token"],
            confirm=True,
            clearance=True,
        )
        return self.state["applied"]

    def page(self, kind, title):
        p = content.page_template(kind) | {
            "id": kind,
            "title": title,
            "status": "published",
        }
        self.doc["pages"].append(p)
        return p

    def test_publication_pages_policy_redirect_rollback_and_restart(self):
        self.assertNotIn("Foam", self.html())
        self.assertEqual(json.loads(self.html("/api/catalog"))["products"], [])
        self.assertEqual(self.request("/hero.webp")[0], 404)
        self.doc["brand"].update(
            name="Folio Press", headingFont="Georgia", button="pill"
        )
        p = self.page("about", "Studio")
        p.update(
            slug="studio",
            seoTitle="Studio journal",
            seoDescription="Meet the print team",
        )
        p["sections"][0].update(description="Our **notebooks**\n- Linen\n- Paper")
        self.doc["header"]["items"] = [content.link("Visit", "page:about")]
        private = self.page("custom", "Private draft")
        private.update(status="draft", slug="private-notes")
        self.page("privacy", "Privacy")
        self.save()
        self.assertNotIn("Folio", self.html())
        self.html("/pages/studio", 404)
        self.post("prepare", 409, version=self.state["draft"])
        self.doc["pages"][-1]["sections"][0]["description"] = (
            "Merchant-provided QA policy text"
        )
        self.save()
        self.post("prepare", 409, version=self.state["draft"])
        self.doc["pages"][-1]["approved"] = True
        self.save()
        version = self.publish()
        before = self.html("/pages/studio")
        for text in (
            "<title>Studio journal",
            "Meet the print team",
            "<strong>notebooks</strong>",
            "<li>Linen</li>",
            "/pages/privacy",
        ):
            self.assertIn(text, before)
        self.restart()
        for path in (
            "/",
            "/admin",
            "/collections",
            "/cart",
            "/checkout",
            "/tracking",
            "/pages/studio",
            "/products/missing",
        ):
            html = self.html(path, 404 if path == "/products/missing" else 200)
            self.assertIn("Folio Press", html)
            for marker in (
                "Foam Field",
                "FOAMFIELD",
                "Nerf",
                "private-notes",
                "Private draft",
                "/sample.js",
            ):
                self.assertNotIn(marker, html)
        self.assertIn("/pages/privacy", self.html("/checkout"))
        self.assertNotIn("private-notes", self.html("/sitemap.xml"))
        self.html("/pages/private-notes", 404)
        p.update(slug="atelier", title="New studio")
        self.save()
        self.assertIn(
            "New studio",
            self.post("preview", view="page:about", document=self.doc)["html"],
        )
        self.html("/pages/atelier", 404)
        other = self.publish()
        self.assertEqual(self.request("/pages/studio")[1]["location"], "/pages/atelier")
        self.assertIn("/pages/atelier", self.html("/sitemap.xml"))
        self.assertIn("New studio", self.html("/pages/atelier"))
        self.assertTrue(self.post("compare", base=version, version=other)["changes"])
        private.update(slug="studio", status="published")
        self.save()
        self.post("prepare", 409, version=self.state["draft"])
        self.publish(version)
        self.assertEqual(self.state["history"][0]["action"], "Rolled back")
        self.assertEqual(self.request("/pages/atelier")[1]["location"], "/pages/studio")
        self.post("restore", confirm=True, version=other)
        self.assertEqual(self.state["document"]["pages"][0]["slug"], "atelier")
        self.assertIn("<title>Studio journal", self.html("/pages/studio"))
        self.doc = self.state["document"]
        self.doc["pages"][0]["status"] = "archived"
        self.save()
        self.post("prepare", 409, version=self.state["draft"])
        self.doc["header"]["items"] = []
        self.save()
        self.publish()
        for slug in ("atelier", "studio"):
            self.html("/pages/" + slug, 404)

    def test_admin_session_expiry_conflicts_and_audit_failure(self):
        self.doc["brand"]["name"] = "Bindery"
        self.save()
        version = self.state["draft"]
        self.post("apply", 403, confirm=True)
        prepare = {
            "action": "prepare",
            "version": version,
            "revision": self.state["revision"],
        }
        for cookie in (None, self.login("DRIVER")):
            self.assertEqual(self.request("/api/cms", prepare, cookie=cookie)[0], 403)
        for headers in (
            {"Origin": "https://elsewhere.test"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(
                self.request("/api/cms", prepare, headers=headers, cookie=self.admin)[
                    0
                ],
                403,
            )
        fields = {
            "confirm": True,
            "clearance": True,
            "token": "fake",
            "version": version,
        }
        self.post("publish", 409, **fields)
        fields["token"] = self.post("prepare", version=version)["token"]
        self.post("publish", 403, **(fields | {"confirm": False}))
        self.post("publish", 403, **(fields | {"clearance": False}))
        with patch.object(self, "admin", self.login()):
            self.post("publish", 409, **fields)
        with self.db:
            self.db.execute("UPDATE cms_reviews SET expires=0")
        self.post("publish", 409, **fields)
        fields["token"] = self.post("prepare", version=version)["token"]
        with patch.object(self.app, "audit", side_effect=self.app.Failure("test", 409)):
            self.post("publish", 409, **fields)
        self.assertEqual(
            {k: v for k, v in self.state.items() if k != "target"}, self.get()
        )
        self.assertNotIn("Bindery", self.html())
        data = {
            "action": "save",
            "document": self.doc,
            "revision": self.state["revision"],
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(
                pool.map(
                    lambda _: self.request("/api/cms", data, cookie=self.admin)[0],
                    range(2),
                )
            )
        self.assertEqual(sorted(codes), [200, 409])
        self.post("publish", 409, **fields)
        self.state = self.get()
        self.publish()
        self.assertIn("Bindery", self.html())
        self.assertEqual(
            self.db.execute(
                "SELECT actor FROM admin_audit WHERE action='CMS publish'"
            ).fetchone()[0],
            self.env_live["ADMIN_EMAIL"],
        )

    def test_media_on_private_page_replacement_and_protected_history(self):
        self.post("upload", photo=fixture(), **META)
        p = self.page("custom", "Studio")
        p["sections"] = [content.section("cards")]
        b = p["sections"][0]["blocks"][0]
        b["mobileImage"] = {"id": 1, "alt": "Personal notes"}
        self.save()
        self.post("prepare", 409, version=self.state["draft"])
        p["status"] = "draft"
        self.save()
        self.publish()
        url = "/cms-media/1.webp"
        self.assertEqual(self.request(url)[0], 404)
        self.post("metadata", id=1, **(META | {"rights": "owned"}))
        p["status"] = "published"
        self.save()
        live = self.publish()
        self.assertEqual(self.request(url)[0], 200)
        self.assertEqual(self.request("/cms-media/1-thumb.webp")[0], 404)
        self.post("metadata", 409, id=1, **META)
        self.post(
            "replace",
            id=1,
            photo=fixture(),
            confirm=True,
            **(META | {"rights": "licensed"}),
        )
        b["mobileImage"]["id"] = 2
        self.save()
        self.publish()
        self.assertEqual(self.request(url)[0], 404)
        self.post("delete", 409, id=1, confirm=True)
        self.post("metadata", id=1, **META)
        self.post("prepare", 409, version=live)
        self.assertEqual(self.request("/cms-media/2.webp")[0], 200)

    def test_validated_components_catalog_references_and_support(self):
        self.doc["sections"] = [
            content.section(kind) for kind in content.KINDS if kind != "core"
        ]
        for tpl in self.doc["templates"].values():
            tpl["sections"].insert(
                0, content.section("rich") | {"description": "A new collection"}
            )
        for section in self.doc["sections"]:
            if section["kind"] == "video":
                section["embed"] = "https://vimeo.com/123456789"
            if section["kind"] == "featured":
                section["blocks"][0]["link"] = "/products/paper"
            if section["kind"] == "collections":
                section["blocks"][0]["link"] = "/collections?category=Stationery"
        self.save()
        self.post("prepare", 409, version=self.state["draft"])
        with self.db:
            self.db.execute("""INSERT INTO products(id,name,category,series,price,image,description,feature)
             VALUES('paper','Notebook','Stationery','Paper',400,'/product-photos/paper/image.webp','Pages','Linen')""")
        self.publish()
        html = self.html()
        for word in (
            "data-featured=",
            "Stationery",
            'data-form="support"',
            "theme-faq",
            "theme-divider",
            "theme-slideshow",
        ):
            self.assertIn(word, html)
        for path in ("/collections", "/cart", "/products/paper"):
            self.assertIn("A new collection", self.html(path))
        response = self.request(
            "/api/support",
            {"email": "visitor@paper.test", "detail": "Question about notebooks"},
        )
        self.assertEqual(response[0], 200)
        self.assertIn(
            json.loads(response[2])["id"],
            self.db.execute(
                "SELECT payload FROM outbox WHERE kind='support'"
            ).fetchone()[0],
        )

    def test_migration_preserves_original_bytes_and_requires_review(self):
        old = json.dumps(legacy())
        with self.db:
            self.db.execute("UPDATE cms_versions SET document=?", (old,))
            self.db.execute("DROP TABLE cms_reviews")
            self.db.execute("DROP TABLE cms_paths")
        self.restart()
        self.state = self.get()
        self.assertEqual(
            self.db.execute("SELECT document FROM cms_versions").fetchone()[0], old
        )
        self.assertEqual(len(self.state["document"]["sections"][3]["blocks"]), 6)
        self.post("prepare", 409, version=1)
        self.assertNotIn("Foam", self.html())
        self.doc = self.state["starter"]
        self.save()
        self.publish()
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_unsafe_destinations_routes_and_malformed_settings(self):
        for url in (
            "//bad.test",
            "javascript:alert(1)",
            "/admin?x",
            "data:text/plain,A",
            "action:manage-catalog",
            "https://user:pwd@fake.test",
            "https://example.test/%0a",
            "/api/logout",
            "/pages/test",
            "https://evil.test\\bad",
        ):
            doc = deepcopy(self.doc)
            doc["header"]["items"][0]["link"] = url
            self.post("save", 400, document=doc)
        p = self.page("about", "Our studio")
        for slug in (*content.RESERVED, "../test", "UPPER", "red%20book"):
            p["slug"] = slug
            self.post("save", 400, document=self.doc)
        p["slug"] = "our-studio"
        p["seoTitle"] = "<script>alert(1)</script>"
        self.post("save", 400, document=self.doc)
        p["seoTitle"] = ""
        self.doc["templates"]["cart"]["sections"].clear()
        self.post("save", 400, document=self.doc)
        self.assertEqual(self.get()["revision"], 1)

    def test_page_templates_responsive_art_direction_and_menu_controls(self):
        self.post("upload", photo=fixture(), **(META | {"rights": "licensed"}))
        art = {"id": 1, "alt": "Studio insignia"}
        self.doc["brand"].update(
            logo=art,
            mobileLogo=art,
            favicon=art,
            headerText="#304050",
            width=1450,
            border="dashed",
            button="pill",
            headingSize=60,
        )
        self.doc["footer"].update(
            logo=art,
            showNewsletter=True,
            showContact=False,
            contact="Hidden number",
            showPayments=True,
            columns=2,
        )
        self.doc["footer"]["groups"].append(
            {
                "title": "More",
                "items": [content.link("Explore", "https://pages.example/studio")],
                "visible": True,
            }
        )
        self.doc["header"].update(
            layout="stacked",
            sticky=True,
            items=[
                content.link("Discover", "")
                | {
                    "children": [
                        content.link("Studio", "page:about")
                        | {"children": [content.link("Questions", "page:faq")]}
                    ]
                },
                content.link("Support", "action:support") | {"device": "mobile"},
            ],
        )
        self.doc["announcement"].update(
            visible=True,
            dismiss=True,
            rotate=True,
            seconds=12,
            items=[
                {"label": "Read the journal", "link": "page:about"},
                {"label": "See our process", "link": ""},
            ],
        )
        for kind, title in content.PAGES.items():
            p = self.page(kind, title)
            p["sections"][0].update(description="Synthetic approved text for " + title)
            if kind in content.POLICY:
                p["approved"] = True
        self.save()
        self.publish()
        for kind in content.PAGES:
            page = self.html("/pages/" + kind)
            self.assertIn("Synthetic approved text", page)
            self.assertNotIn("Hidden number", page)
            for marker in (
                "/cms-media/1.webp",
                "--heading-size:60px",
                "--max:1450px",
                "1px dashed",
                'data-buttons="pill"',
                "stacked sticky",
                'data-cycle="12"',
                "data-dismiss",
                'href="/pages/faq"',
                'class="only-mobile"',
                'data-form="subscribe"',
                "https://pages.example/studio",
            ):
                self.assertIn(marker, page)
        for kind in content.POLICY:
            self.assertIn("/pages/" + kind, self.html("/checkout"))
        self.doc["announcement"]["visible"] = False
        self.doc["footer"]["showMenus"] = False
        self.save()
        self.publish()
        html = self.html()
        self.assertNotIn("Read the journal", html)
        self.assertNotIn("https://pages.example/studio", html)
        self.assertIn("/pages/warranty", html)

    def schedule(self, page="", wrong_scope=False):
        import time

        ident = self.state["draft"]
        release = self.post("prepareSchedule", version=ident, page=page)
        due = int(time.time()) + 3600
        args = {
            "version": ident,
            "token": release["token"],
            "confirm": True,
            "clearance": True,
        }
        if wrong_scope:
            self.post("schedule", 409, **args, page="", due=due)
            self.post("publish", 409, **args)
        self.post("schedule", **args, page=page, due=due)
        return due

    def test_schedule_page_only_survives_restart_and_protects_later_edits(self):
        import cms

        promo = self.page("custom", "Seasonal release")
        promo.update(slug="seasonal", status="draft")
        self.doc["brand"]["name"] = "Private brand"
        self.save()
        due = self.schedule(promo["id"], True)
        self.html("/pages/seasonal", 404)
        self.restart()
        promo["title"] = "Later draft"
        self.save()
        with self.db:
            self.assertFalse(cms.run_due(self.db, False, due - 1))
            self.assertTrue(cms.run_due(self.db, False, due))
        self.assertFalse(cms.run_due(self.db, False, due + 1))
        self.assertIn("Seasonal release", self.html("/pages/seasonal"))
        self.assertNotIn("Private brand", self.html())
        self.assertEqual(self.get()["document"], self.doc)
        self.assertEqual(self.get()["schedules"][0]["status"], "Published")

    def test_schedule_cancellation_conflicts_and_rights_recheck(self):
        import cms

        self.doc["brand"]["name"] = "Autumn"
        self.save()
        due = self.schedule()
        self.post("cancelSchedule", id=self.state["target"], confirm=True)
        self.assertFalse(cms.run_due(self.db, False, due))
        self.schedule()
        self.doc["brand"]["name"] = "New collection"
        self.save()
        self.publish()
        with self.db:
            self.assertTrue(cms.run_due(self.db, False, due + 60))
        self.assertIn("New collection", self.html())
        self.state = self.get()
        self.assertEqual(self.state["schedules"][0]["status"], "Blocked")
        self.post("upload", photo=fixture(), **(META | {"rights": "owned"}))
        media = self.state["target"]
        self.doc["brand"]["logo"] = {"id": media, "alt": "Logo"}
        self.save()
        due = self.schedule()
        self.post("metadata", id=media, **(META | {"rights": "unverified"}))
        with self.db:
            self.assertTrue(cms.run_due(self.db, False, due))
        self.assertNotIn("/cms-media/", self.html())
        self.assertTrue(
            any("licence" in job["detail"] for job in self.get()["schedules"])
        )

    def test_schedule_entire_saved_site(self):
        import cms

        self.doc["brand"]["name"] = "First release"
        self.save()
        due = self.schedule()
        with self.db:
            self.assertTrue(cms.run_due(self.db, False, due))
        self.assertIn("First release", self.html())
        self.assertEqual(self.get()["draft"], self.get()["applied"])
