# Module 02 · Storefront Editor

The editor runs inside FOAMFIELD’s existing admin dashboard. It uses Python, SQLite, Pillow and browser JavaScript. Changes apply only to a local demo. No hosting, deployment, payment or fulfilment service is required.

![Homepage editing with a private desktop preview](cms-editor.png)

## Editing a local demo

Follow the [local setup](../README.md#preview), use a private demo database and sign in at [Storefront Editor](http://localhost:3000/admin?section=editor) with the demo dispatcher account. The following screenshots show a fictional “Field Days” design with original artwork drawn by the browser test. It exists only in a temporary test database.

| View | What to do |
| --- | --- |
| [Homepage](cms-editor.png) | Select a section to edit its text. Add up to 20 information sections with an optional image and text alignment. Use the eye to hide a section, drag the row or activate the arrow buttons with Enter or Space. Built-in sections can be hidden. Custom sections can also be removed. **Restore default homepage** resets the working sections, including the banner, and keeps the branding. |
| [Banners](cms-banner.png) | Choose or upload a desktop image and an optional mobile crop. The alternative text follows the selected image as the viewport changes. Edit the eyebrow, heading, accent line and description. Set the focal point, fit, zoom, overlay and opacity. The minimum height is specific to the device. Zero lets the text determine the height. |
| [Branding](cms-branding.png) | Edit the website name, logo, favicon, colour palette, header height, footer alignment, typefaces, body size, radius and spacing. The admin shell keeps its own styling. |
| [Layout](cms-layout.png) | Choose a section and device, then adjust width, vertical margin, padding and the columns available for that component. A padding value of `-1` preserves the original spacing. Background and visibility apply across devices. |
| [Media Library](cms-library.png) | Search names, alternative text, source and licence records. **Details** shows usage by version and placement. **Replace** uploads a new file and changes matching placements in the working copy. |
| [Preview](cms-mobile.png) | Inspect the unsaved design at 1440, 768 and 390 CSS pixels. The preview is scaled to fit the available space. The tablet rules cover widths above 660 through 950 pixels. At 660 pixels or below the mobile image takes precedence. |
| [Version History](cms-history.png) | Review timestamp, editor, source and applied status. Choose [Preview](cms-version-preview.png) on a row to inspect the saved design at any of the three widths. **Back to history** preserves unsaved edits. Restoring or resetting creates a new draft. |

**Save draft** records the working copy. It is shared by administrators. The **Apply to demo** button becomes available for a saved draft in demo mode. Review the design, confirm the change and open the [applied storefront](cms-storefront.png) in a separate browser session. The confirming administrator can also be the author. There is no separate reviewer role.

Application, restoration, reset, section removal and permanent file deletion require confirmation in the UI. Leaving with unsaved design edits prompts for confirmation. A stale editor receives HTTP 409. Record any unsaved work before reloading and reconciling it with the latest draft.

## Persistence and recovery

Back up the private SQLite database before upgrading. At startup, after the existing database mode checks, [the migration](../cms/schema.sql) and initial version are created in a write transaction. Repeated startups retain the current pointers and existing commerce records. The original design is version 1.

| Table | Stored data |
| --- | --- |
| `cms_versions` | Complete design JSON, action, source version, editor identity and UTC timestamp. Applying, restoring and resetting append versions. |
| `cms_state` | A single row with draft and applied version IDs and an optimistic concurrency counter for all writes. |
| `cms_media` | Normalised WebP bytes, thumbnail, dimensions, name, alternative text, rights status, provenance, licence notes, uploader and creation time. |
| `cms_usage` | Version, image, placement and visibility. All saved references protect their files from deletion, including hidden and historical placements. |
| Existing `admin_audit` | Administrator, CMS action, version or media ID and time. Recent events appear under **Reports**. |

[Server handlers](../server.py) check the session and administrator role before accepting CMS requests. A write takes an immediate SQLite transaction, rechecks the session and revision, and saves the mutation, references and audit record together. A failure rolls back the whole change. The CMS writes no catalogue, stock, payment, order or MCF records. Product cards in the preview use the existing public catalogue.

To roll back a visible design, restore a previous version, review the new draft and confirm **Apply to demo**. The original saved version remains available. The existing [demo recovery procedure](../README.md#restore-a-synthetic-demo) applies to the entire database, including CMS content. Keep backups private. A restored demo retains its existing account lock and reactivation requirements.

## Rendering and access

- `GET /api/cms` returns the admin editor state. JSON posts to the same route support `preview`, `save`, `apply`, `restore`, `reset`, `upload`, `replace`, `metadata` and `delete`. Writes require the current revision. Apply, restore, reset, replace and delete also require an explicit confirmation flag. The server checks browser request origin and fetch metadata, and returns non-cacheable responses.
- Preview accepts either a working `document` or a saved `version` ID. Inspecting a saved design leaves the revision, draft and applied version unchanged. The preview shows the selected layout and content with the current public catalogue.
- [Validation](../cms/content.py) restricts document fields, component counts, plain text, image IDs, font names, colours, numeric ranges and layout choices. [Rendering](../cms/render.py) escapes copy and substitutes it into [fixed HTML templates](../templates/home). Typed settings produce shared CSS variables and responsive rules in a nonce-authorised stylesheet. There is no free-form HTML, CSS, JavaScript or remote asset URL input.
- The [editor](../public/cms.js) sends unsaved state for validation and rendering without storing a version. Its preview is an inert sandboxed frame with no script or form privileges. Public routes read only the applied snapshot in demo mode. Live mode retains the original storefront and rejects application. A query parameter cannot select a draft.
- `/cms-media/<id>.webp` serves only visible applied demo images to visitors. Unused, hidden-only, historical-only and draft-only files require admin access. The `-thumb.webp` variant is private. Neither the library metadata nor the version list is embedded in public HTML.

## Media and rights

JPEG, PNG and WebP uploads use the existing 5 MiB and 24 megapixel checks. Animated CMS files are rejected. Pillow applies orientation, resizes within 1200 × 1200, preserves transparency and re-encodes a clean WebP. Thumbnails fit within 360 × 240. The library reports the stored dimensions and byte size. Original files and embedded metadata are discarded.

Library changes persist immediately. Each saved design keeps its image IDs and alternative text. Replacing an image or editing its text in the working copy requires saving and applying the design to change what visitors see. Only files with no saved references can be permanently deleted.

**Replace** assigns a fresh media ID and requires a new rights assessment. After confirmation, an unused original is removed in the transaction that stores the new image and audits both IDs. If any saved version uses the original, the library keeps it so that historical previews and restores continue to work. A failed replacement leaves the original intact.

Uploads default to **Unverified** and cannot appear in a newly applied visible placement until an administrator records the source and permission basis. A rights label records the administrator's assessment. It grants no commercial permission. Remove an image from the applied design before changing it back to unverified. The [13 bundled WebPs](ASSET_LICENSING_REGISTER.md) remain outside the upload library and still lack commercial clearance.

## Verification

Run from the repository root with the Python environment active and the [development dependencies](../README.md#development-checks) installed.

```sh
npm run check:cms
npm run check:static
python -m unittest checks.cms_checks checks.security_checks checks.mcf_checks
npm run check:browser
ruff check server.py auth.py cms mcf checks
mypy --explicit-package-bases --check-untyped-defs --ignore-missing-imports cms mcf server.py auth.py checks
npm run build
```

The [integration tests](../checks/cms_checks.py) use temporary databases and synthetic images. They exercise migration and restart, administrator and origin checks, input rejection, hidden media, rights, replacement, draft isolation, historical preview, restoration, stale revisions and rollback on audit failure. The [Chromium test](../checks/cms.spec.mjs) uses a separate temporary server on port 4319. It tests the editor, three preview widths, an anonymous visitor, keyboard and drag reordering, responsive alternative text, media editing, reset and overflow at 768 and 320 pixels. Set `CMS_SCREENSHOTS=1` when running the CMS browser project to regenerate the nine PNGs in this directory.

### Local results on 13 December 2026

| Check | Result |
| --- | --- |
| Python integration and regression suites | 66 passed, including 11 CMS tests |
| Playwright and served HTML | 74 passed, including the Chromium editor workflow and storefront regressions across Chromium, Firefox and WebKit |
| Static checks | Four JavaScript files passed syntax checks and four stylesheets passed Stylelint. Ruff passed on the changed Python files. The branch still has two import-order findings in the unrelated demo recovery scripts. |
| Type and dependency checks | mypy passed on 21 Python files. pip reported no broken requirements. |
| Offline MCF regression | All seven contract examples validated against checksum-pinned models. No live provider requests or orders were made. |
| Runtime archive | 53 files packaged, extracted and smoke-tested against a temporary database |

The editor supports one responsive hero and predefined sections. Preview is visual only. Check contrast and wrapping with the chosen text, images and colours before applying. History and media are retained in SQLite without automatic pruning. Monitor database and backup size as versions accumulate. Commercial publication, asset clearance and production acceptance remain outside this module.
