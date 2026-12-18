# FOAMFIELD asset licensing register

Reviewed 12 December 2026 on `dev/frontend-maintenance`. **Commercial image publication is on hold for all 13 WebPs.** Three locally hosted fonts have verified licences. The review covers the tracked storefront, templates, catalogue, licence files and dependency manifests. There was no access to private contracts or operator uploads.

## Files and decisions

All 16 files entered Git in `5f2b435`. SHA-256 identifies the exact bytes reviewed. The image dimensions are in pixels. All images decoded and were visually checked. No faces, customer labels, EXIF or XMP were apparent. Neither the pixels nor file metadata established permission. The HTTP check compares the served files with this inventory.

| File | Use or font identity | Commercial status | SHA-256 |
| --- | --- | --- | --- |
| `public/commander-hasbro.webp` | Main listing · 900 × 900 | Hold · Hasbro credit only | `06693d3f088696104a1def26153c6501703b5e8f766c6400a6346f37b4074763` |
| `public/eaglepoint-hasbro.webp` | Main listing · 900 × 900 | Hold · Hasbro credit only | `4aa1fdbf53c88bd64136dc86a3c5723a724269c8a20c666c8e60287339fb0906` |
| `public/motoblitz-hasbro.webp` | Main listing · 900 × 900 | Hold · Hasbro credit only | `59522b9776f47db0e11cb39a80ca175452003e2a4cd2a84239175aa5442b2df0` |
| `public/refill-hasbro.webp` | Main listing · 900 × 900 | Hold · Hasbro credit only | `fb5532619161e65bbd1f1ba96d1bae28795dad1e162d464247f82172c3cfd080` |
| `public/commander-packaging.webp` | Gallery · 900 × 900 | Hold · source unknown | `c7ed89c06bebc562f035dc3784586a05db7961634649ef7edd8f0d3b6c66688c` |
| `public/eaglepoint-packaging.webp` | Gallery · 900 × 900 | Hold · source unknown | `7dc0259c70ef2d3976f6f6fd909994903ebfeb394a211a63a1ce8c5d5866607a` |
| `public/motoblitz-packaging.webp` | Gallery · 900 × 900 | Hold · source unknown | `6a1ad432b34f3c64b68e148f95de36e597c142fa26fcfa36eec6599f089a626a` |
| `public/refill-packaging.webp` | Gallery · 900 × 900 | Hold · source unknown | `8719d977178dd2259a0c5a78a488e750033279bdb30c451a695d6e99d68a194e` |
| `public/hero.webp` | Homepage banner · 1500 × 1000 | Hold · creator unknown | `709ba95b82e055548b3fc465ea110aad03b3a719851cc1362e01eb68c14fbe64` |
| `public/commander.webp` | Legacy URL · 627 × 627 | Hold · creator unknown | `6531e55bee4d0cfbb237f10ec34877e14652ec1ec62695b7c397c83628aa392c` |
| `public/eaglepoint.webp` | Legacy URL · 627 × 627 | Hold · creator unknown | `4ced0f21ab24c51d4b4315d8403b2aa402f283cf9e54b18056cd4a0885bb09e4` |
| `public/motoblitz.webp` | Legacy URL · 627 × 627 | Hold · creator unknown | `024d58d92ada640cef5f3bb09a0cd459cdbfe5b59828e020a0e7839ce5ce5cac` |
| `public/refill.webp` | Legacy URL · 627 × 627 | Hold · creator unknown | `a2fc0103a0654a9be89e96625ca516cad857662b1acaf363a0670f2dadd328a3` |
| `public/barlow-800.woff2` | Barlow Condensed ExtraBold 1.408 | Verified · OFL 1.1 | `2515494e8cc2ca07c86ea78766cfa104b796aa6ed5d66821c01d51dbb0b52bce` |
| `public/barlow-900-italic.woff2` | Barlow Condensed Black Italic 1.408 | Verified · OFL 1.1 | `b58672f4b405724353d140e19cfead74fefc9004271e846d4884cd9b76f36dbf` |
| `public/dm-sans.woff2` | DM Sans 9pt variable 4.004 | Verified · OFL 1.1 | `9fea608a947e67020c33cad9a6fe3d60c54119dfb8cff87768a8117a15ed7543` |

## Image decisions and evidence needed

| Group | Available evidence | Action before commercial use |
| --- | --- | --- |
| Four main photographs | [Catalogue](../catalog.json) selects these files. [Footer](../templates/store-footer.html) credits Hasbro. The [product references](DEMO_ACCEPTANCE_REPORT.md#catalog-and-image-provenance) support product descriptions. No original download record, photographer agreement or commercial image grant was found. | Obtain permission from the rightsholder or an authorised supplier covering these exact photographs and intended use, or replace them with cleared photos. |
| Four packaging photographs | [Gallery code](../server.py) associates each file with a product ID. Packaging and branding are visible. Photographer, image source and permission remain unverified. | Confirm photo rights and the scope for packaging artwork and marks. Obtain documented clearance or remove or replace each gallery photo. |
| Banner | [Stylesheet](../public/style.css) references the illustration. The project describes it as illustrative. No author, original file, creation record or licence was supplied. | Have the owner document creation, commercial rights and any applicable tool or stock terms, or commission a cleared replacement. |
| Four legacy illustrations | Startup updates matching demo catalogue paths, but `PUBLIC_FILES` still exposes direct URLs. No creator or licence evidence was found. | Obtain the same provenance as for the banner or exclude the files and their routes from the commercial build. Check old links and caches. |

The [Hasbro commercial permissions form](https://docs.hasbro.com/upload/legal/intellectualpropertyform.pdf#page=1) calls for express consent. A credit, supplier listing or submitted request provides insufficient evidence of a grant. No permission request was sent. The project owner should review product names, marks and any implied endorsement separately.

For each release candidate, record the file hash, source, rightsholder, private approval reference, channels, territory, duration, allowed edits, credit wording, renewal date and approving owner. Keep contracts and personal contact details in restricted storage. Recheck changed files and rendered placements. A replacement needs its own evidence. Apply this process to database-backed product and gallery uploads before publishing them, including a check for identifying details.

## Font evidence

The three WOFF2 hashes matched the Latin files returned by the [Google Fonts stylesheet](https://fonts.googleapis.com/css2?family=Barlow+Condensed:ital,wght@0,800;1,900&family=DM+Sans:wght@400..800&display=swap) on the review date. FontTools confirmed the family, version, copyright and OFL link in each name table. The repository licence texts matched the corresponding Google Fonts texts after normalising whitespace.

| Family | Local notice and upstream grant | Matching files |
| --- | --- | --- |
| Barlow Condensed | [2017 Barlow Project Authors](../licenses/Barlow-Condensed-OFL.txt) · [Upstream OFL](https://github.com/google/fonts/blob/main/ofl/barlowcondensed/OFL.txt) | [800](https://fonts.gstatic.com/s/barlowcondensed/v13/HTxwL3I-JCGChYJ8VI-L6OO_au7B47b1z3bWuQ.woff2) · [900 italic](https://fonts.gstatic.com/s/barlowcondensed/v13/HTxyL3I-JCGChYJ8VI-L6OO_au7B6xTrW3bmu4kG.woff2) |
| DM Sans | [2014 DM Sans Project Authors](../licenses/DM-Sans-OFL.txt) · [Upstream OFL](https://github.com/google/fonts/blob/main/ofl/dmsans/OFL.txt) | [Variable weight](https://fonts.gstatic.com/s/dmsans/v17/rP2Yp2ywxg089UriI5-g4vlH9VoD8Cmcqbu0-K4.woff2) · font axis 100–1000, CSS range 400–800 |

The [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/) allows commercial embedding subject to its conditions. Retain the copyright, licence texts and metadata with distributed fonts. Keep the fonts under OFL, avoid standalone font sales or endorsement claims and check naming conditions before modifying them. The storefront serves the fonts locally. The repository's `licenses/` directory is outside the public file list. Verify notice inclusion in any release package. [OFL webfont guidance](https://openfontlicense.org/ofl-faq/)

## Other assets and dependencies

| Scope | Evidence and decision |
| --- | --- |
| Header, footer and brand | [Header](../templates/store-header.html) contains three inline SVGs for search, account and cart. The wordmark is styled text with a star glyph. No icon package or separate logo file was found. Origin and ownership of the inline drawings and brand remain unverified. Obtain project-owner confirmation or replace any uncleared artwork before release. |
| Client code and copy | Three HTML shells, three scripts, three stylesheets, three templates and `catalog.json` are project sources. No remote script, embedded third-party widget, icon font, inline image payload or vendored client library was found. No general repository licence or chain of title was established. Confirm contributor and copy rights with the owner. The design reference in the README grants no reuse rights. |
| External destinations | [Storefront links](../public/app.js) open Hasbro manuals and Google Maps. Stripe URLs occur in server integration code. No manuals, map tiles or payment-provider SDK assets are shipped. Reassess terms before embedding external material. |
| Runtime | [Pillow 13.0.0](../requirements.txt) is installed separately. The reviewed Windows wheel includes its [MIT-CMU notice](https://pillow.readthedocs.io/en/stable/about.html#license) and 12 native component notices in its distribution licence file. Preserve those notices and review the actual Python, SQLite, Pillow and native builds if distributing a runtime. No runtime binaries are tracked. |
| Development and CI | All 50 dependency entries in [package-lock.json](../package-lock.json) are marked development-only. Declared licences include MIT, MIT-0, MPL-2.0, Apache-2.0, PSF-2.0, BSD-3-Clause, CC0-1.0 and ISC. The [workflow](../.github/workflows/frontend-static.yml) references checkout, setup-node and setup-python. Tools, browsers and actions are outside the storefront bundle. Manifest declarations alone do not verify redistribution rights for a future tool bundle. |
