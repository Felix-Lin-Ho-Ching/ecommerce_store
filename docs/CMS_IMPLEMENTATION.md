# Module 1 · Storefront Editor

The [editor](../public/cms.js) is part of the existing administrator dashboard. It stores complete website designs in SQLite and renders them through the same Python components for visitors and private previews. The Paper Arc example below was created in a disposable local database using only dashboard controls.

![Editor showing the responsive Paper Arc site](theme-editor.png)

[Published desktop](theme-desktop.png) · [Published mobile](theme-mobile.png) · [Dashboard rebrand test](../checks/publishing.spec.mjs)

## Author a site

Sign in at `/admin`, then open **Overview → Edit store name** or **Storefront Editor**. **Pages** is also available in the main sidebar. The draft is shared among administrators. A visitor, customer or driver cannot read it. The primary administrator is the configured account. Public registration cannot grant this role. Only invite people you trust as administrators because they share store editing permissions.

| Area | Controls and behaviour |
| --- | --- |
| Global Branding | Change the display name, optional title suffix, logos, favicon, palette, typography, button and border styles, page width, spacing and nine shopping labels. The admin shell uses the applied or published identity with its own operational styling. The demo calls this tab Branding. A custom search title takes priority. Clear it with Marketing → Search and social metadata → Home → Use storefront title. |
| Header and Navigation | Choose layout, sticky behaviour and inline or expandable mobile navigation. Edit labels and targets. Add up to three levels of links. Set device visibility on each entry. Leave a parent destination empty to use it only as a dropdown. Search, account, cart and keyboard skip links remain available. |
| Announcement Bar | Add text and optional destinations. Set colours, size, alignment, rotation speed and dismissal. Multiple announcements and slides have manual controls. Automatic rotation starts paused when reduced motion is requested. The demo warning is independent. |
| Footer | Set the logo, company description, contact, copyright, groups, columns, social links, newsletter, colours and visibility. Payment display follows the application checkout mode. Published policies remain available even when footer menus are hidden. |
| Homepage and Banners | Select a section type, then add, duplicate, reorder, hide or remove a section. Repeat within a section to edit individual blocks. Drag the grip or use the labelled arrows with Enter or Space. Banners support desktop and mobile art, focal points, fit, zoom, overlay, height and editable actions. Restore default homepage changes only the working homepage. |
| Layout | Choose 1440, 768 or 390 pixel previews. Each section stores width, vertical padding, margin, supported columns and applicable minimum heights by device. Use −1 for default padding and zero for automatic columns and height. Tablet styling covers 661–950 pixels, mobile up to 660. |
| Page Templates | Add content before or after the locked shopping component on collection, product, cart, checkout and account pages. The component can move but cannot be deleted or hidden. The product preview shows a current example product and the cart preview uses an empty cart. Catalog data is read at display time. |
| Media Library | Search, inspect rights and saved placements, upload, replace and edit alternative text. See the media lifecycle below. |
| Preview and Publication History | Inspect the current working copy, preview a saved snapshot, compare any two versions or restore a version. Use the page selector when previewing a saved version. The demo calls this tab Version History. |

**Start clean** in Global Branding replaces the working design, menus and pages with a neutral starter. **Remove sample styling** keeps an older design's editable sections and removes the sample theme styling and bundled banner flag. Review every inherited word, link, asset and claim. Use the Marketing screen to review any pre-existing SEO overrides for the homepage, catalog or products. They take precedence over default title formatting.

## Sections, cards and pages

Available sections include hero, video, slideshow, image with text, rich text, product grid, featured products and collections, benefits, cards, button groups, FAQ, newsletter, contact details and form, and divider or spacing. The older guides become editable cards. A block can have its own title, description, image pair, crop, icon, label, link, colours, alignment and visibility. Featured product and collection blocks need matching catalog destinations. Product grids use the same public catalog as shopping pages.

In **Pages**, choose Custom page, About us, Contact us, Frequently asked questions, Shipping and delivery, Returns and refunds, Privacy policy, Terms and conditions or Warranty policy. Supply the title, slug, SEO fields and sections. Rich text supports **bold** with `**text**`, emphasis with `_text_` and lists with `- ` at the beginning of a line. Images and links use structured fields. Contact forms create support tickets and queue an acknowledgement with the ticket reference through the existing mail outbox.

A new or duplicated page starts as a private draft with its own ID. Choose **Publish with website** to include it on the next release. Archive it and remove its public links to retire it on the next release. A policy requires visible merchant-supplied text and an approval checkbox. The editor clears approval on content edits. A publication also requires an administrator's confirmation. The templates supply no legal terms. The merchant decides which policies are required and verifies their content.

Addresses use `/pages/<slug>`. Slugs must be lowercase alphanumerics separated by single hyphens. Reserved routes and duplicate slugs are rejected. Menus link by stable page ID. A previously published address issues a non-cacheable 302 directly to the latest published slug for that same page. Rollback can reverse the redirect. A different page cannot take an old address. Draft and archived pages and their former addresses return 404. Only current published pages enter the sitemap and canonical metadata.

## Reuse a section or tailor a shopping page

- Select a section, enter a unique **Shared section name** and choose **Make reusable**. On another page or template, choose it from **Reusable section** and click **Add linked section**. Changes to content, media, layout, blocks and visibility reach every linked placement in the draft. Each placement keeps its own position. **Unlink this placement** keeps an independent copy. **Duplicate section** also produces an independent copy. Removing the last placement removes the shared section from the picker.
- Open **Page Templates → Product**, choose an active product and click **Create product layout**. Choose its gallery position or stack the content. Add and position sections as usual. Other products continue using their own assignments or the default. **Use default product layout** removes an override. Reset overrides for retired products before publishing.
- Choose **Checkout** to edit the title, introduction, order summary placement and surrounding sections. Choose **Account** to customize the sign-in and customer area at `/account`. The header opens this page when customized. The standard theme keeps the quick account dialog. The checkout sign-in prompt stays in context. The preview uses inert sample fields without customer records. Registration, order history, profile controls, checkout validation and hosted payment fields stay under application or payment provider control.

## Recover work and schedule releases

**Undo** and **Redo** keep up to 30 working changes, grouping continuous typing. Keyboard shortcuts include Ctrl or Command with Z, Shift+Z and Y. A save, restore, reset or publication starts a fresh edit history. Library writes persist independently.

A tab copy protects incomplete edits during reloads. After a short pause, the most recent valid design also gets a private recovery copy for the same signed-in session, available for up to 24 hours. Reopen the editor while still signed in to recover that design after closing a tab. The editor asks before restoring over a changed draft. Recovery never publishes or advances the shared draft. Use **Save draft** before signing out, changing devices or allowing another administrator to continue. Avoid simultaneous edits in several tabs of one session.

1. Save the desired version. In **Pages** choose **Schedule this page** for a single promotion. A page can remain **Draft** until its scheduled release. Only that page replaces or joins the live pages. Existing navigation stays unchanged. For a homepage takeover, menu update or synchronized changes spanning pages, use **Schedule website** in history.
2. Review the preview and differences. Confirm permission and choose a future time within one year. The clock uses the device time zone and shows the UTC equivalent. Check both around daylight saving changes. Confirm the schedule within the 15-minute review window.
3. Use **Refresh schedule** in history to see results or **Cancel schedule** while pending. To reschedule, cancel and review again. A site-wide release and individual releases cannot overlap. A subsequent draft save leaves the scheduled snapshot unchanged.
4. The application checks for due work every five seconds and catches up after a restart. It rechecks administrator access, links, policy approval, asset clearance and live changes under a database write lock. A conflict marks the release **Blocked** with a reason. Correct the issue and review again. Check newer drafts before publishing them so that a newly released page remains included. Production database recovery cancels pending releases.

## Publish or recover

1. **Save draft** creates an immutable snapshot. Unsaved edits prompt before leaving. Another administrator's save or library change causes a stale write to return 409. Preserve local work and reconcile it with the new draft.
2. Inspect **Preview**. Production **Review & publish** returns the exact saved preview, a field comparison and a 15-minute review token. The database stores a digest tied to the session, version and revision. Only the current draft or an earlier production publication qualifies.
3. Check the details, confirm commercial rights and merchant approval, and choose **Confirm publication**. The server rechecks the administrator session, token, revision, asset records, visible destinations, policy text, approval flags and page addresses. The author may confirm their own release. There is no separate reviewer role.
4. **Roll back** selects an earlier publication and uses the same gates. Publication and rollback both append versions and set the live and working pointers together. **Restore** or **Reset original design** instead creates a private draft. History and assets remain intact.
5. Demo databases retain the independent **Apply to demo** confirmation. A production request cannot use it. Production ignores legacy demonstration applications and starts with a neutral design until an approved publication exists. Restart uses the persisted publication.

## Storage, migration and access

Back up the database before upgrading. Startup runs the [idempotent schema](../cms/schema.sql) inside the application startup transaction. It preserves the earlier four tables, IDs, uploaded bytes, history and commerce data. The reader upgrades older designs in memory, including editable card destinations. Only new snapshots use the extended structure. The CMS migration is separate from numbered commerce migrations.

| SQLite object | Purpose |
| --- | --- |
| `cms_versions` | Full document, action, source version, editor and UTC timestamp. The original version remains available. |
| `cms_state` | One working pointer, one applied pointer and a monotonic revision shared with the library. |
| `cms_media` and `cms_usage` | Processed WebPs, thumbnails, dimensions, metadata and per-version references. Hidden and historical placements protect original files. |
| `cms_clips` | Validated MP4 data, linked to the library record and its poster. |
| `cms_recovery` | Last valid private working copy for a session, separate from saved versions. |
| `cms_schedule` | Scheduled version, baseline, page scope, UTC due time, administrator and release outcome. |
| New `cms_paths` | Published slug ownership for redirects. |
| New `cms_reviews` | One expiring review per session with a token digest. |
| New `storefront_products` view | Public active products. Production excludes historic bundled sample listings and uses uploaded product photos. Existing products, inventory and orders are retained. New production databases skip the demo catalog seed. |
| Existing `admin_audit` | The administrator, CMS action, version or media ID and time. |

[Server handlers](../server.py) validate administrator permissions, browser origin and fetch metadata. `GET /api/cms` returns private editor state. JSON actions include `autosave`, `prepareSchedule`, `schedule`, `cancelSchedule`, `preview`, `compare`, `save`, `prepare`, `publish`, `apply`, `restore`, `reset`, `upload`, `replace`, `metadata` and `delete`. Mutations use an immediate SQLite transaction. A failed audit or any failed validation rolls back the mutation, including review consumption, paths and pointer changes.

[Validation](../cms/content.py) restricts fields, IDs, colours, numeric ranges, fonts and component choices. Documents are limited to 1.5 MB, 80 pages, 40 sections per region and 40 blocks per section. Links allow known store paths, catalog references, page IDs, supported actions or validated HTTPS addresses. External destinations never embed scripts or remote images. [Rendering](../cms/render.py) escapes text and emits validated CSS tokens in a nonce-authorized stylesheet. The preview is an inert sandboxed frame with no script or form permissions. Query parameters cannot select private designs.

Only visible applied assets are public at `/cms-media/<id>.webp` and `/cms-media/<id>.mp4`. Production also requires commercial clearance. Draft-only, hidden-only, unused and historical-only assets, all thumbnails and the library metadata require administrator access.

## Media and rights

Use **Media Library → Upload MP4** or upload directly from a placement. Choose an H.264 MP4 with optional AAC audio, up to 32 MiB, five minutes and 4K. The server repackages supported tracks and generates a first-frame WebP poster and thumbnail. Export compatible files before uploading. No transcoding service is required.

- **Banners → Background video** accepts desktop and optional mobile MP4s. Set images for custom posters. Use the overlay, heading and action blocks for readable calls to action. Background video loops muted, supports pause and starts paused for reduced motion. Check the fallback image on mobile.
- **Video** sections accept one MP4 with native controls or a public HTTPS YouTube or Vimeo link. Supply a poster and a transcript or accessible description. The server extracts a provider ID and constructs a fixed player URL. The external player loads after the visitor clicks. Check embedding permissions for each real video. Private previews show the invitation to load without contacting the provider.

JPEG, PNG and WebP uploads use the existing 5 MiB and 24 megapixel checks. Animated image uploads are rejected. Pillow applies orientation, resizes within 1200 × 1200, preserves transparency and re-encodes a clean WebP. Thumbnails fit within 360 × 240. The library reports the stored dimensions and byte size. Original files and embedded metadata are discarded.

Library changes persist immediately. Each saved design keeps its media IDs and alternative text. Replacing an image or editing its text in the working copy requires saving and applying the design to change what visitors see. Only files with no saved references can be permanently deleted.

**Replace** assigns a fresh media ID and requires a new rights assessment. After confirmation, an unused original is removed in the transaction that stores the new file and audits both IDs. If any saved version uses the original, the library keeps it so that historical previews and restores continue to work. A failed replacement leaves the original intact.

Uploads default to **Unverified** and cannot appear in a newly applied visible placement until an administrator records the source and permission basis. A rights label records the administrator's assessment. It grants no commercial permission. Production requires **Original work** or **Licensed** with source and permission evidence for all visible placements. Remove an image from the live design before revoking clearance. Rollback checks the current rights record again. The [13 bundled WebPs](ASSET_LICENSING_REGISTER.md) remain outside the upload library and still lack commercial clearance.

## Verification

Run these commands with the Python environment active and the [development dependencies](../README.md#development-checks) installed.

```sh
npm run check:cms
python -m unittest checks.mcf_checks checks.security_checks checks.cms_checks checks.publishing_checks checks.store_checks
npm run check:static
npm run check:browser
npm run build
```

The [production fixture](../checks/publishing_demo.py) uses a temporary SQLite database, random credentials, placeholder test settings and a loopback-only HTTP server. It starts no SMTP, Stripe or Amazon workers. The [production checks](../checks/publishing_checks.py) exercise restart, schema upgrade, authorization, conflicts, rollback, redirects, policy approval, private media, catalog references, contact tickets and malicious inputs. The [browser workflow](../checks/publishing.spec.mjs) starts with a legacy draft, creates the sample puzzle catalog and artwork, edits and publishes Paper Arc, checks an independent visitor session on desktop and mobile and rolls back a URL change. Set `THEME_SCREENSHOTS=1` for the publishing project to regenerate the three screenshots.

The [demo integration tests](../checks/cms_checks.py) and [demo browser workflow](../checks/cms.spec.mjs) cover legacy behaviour, uploads, isolation, responsive alternative text, drag and keyboard controls, accessibility and recovery. [Feature status](FEATURE_STATUS.md) records the complete local verification.

Content publication changes the site's SQLite state. Infrastructure deployment, browser testing against a public host, verification of actual licences, policy review, mail delivery and live payment or fulfilment transactions remain separate. Legal seller identity, eligibility rules, taxes, shipping rates and currency remain in their existing systems.
