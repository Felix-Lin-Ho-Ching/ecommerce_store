# FOAMFIELD frontend QA report

On 8 December 2026, the public demo passed all 64 local Playwright checks against commit `c23a674dcf2c580536feed1578ea2502bc4ce8e3` on `dev/frontend-maintenance`. GitHub Actions also passed static frontend validation for that commit.

## Local verification

The run used Windows 11 x64, Python 3.12.13, Node.js 24.16.0 and Playwright 1.65.2. The test server used a fresh demo SQLite database on loopback. The viewport sizes below are in CSS pixels.

| Browser | Desktop 1440 × 900 | Tablet 768 × 1024 | Mobile 320 × 740 | Total |
| --- | --- | --- | --- | --- |
| Chromium 159.0.8154.6 | 7/7 | 7/7 | 7/7 | 21/21 |
| Firefox 159.0 | 7/7 | 7/7 | 7/7 | 21/21 |
| WebKit 27.2 | 7/7 | 7/7 | 7/7 | 21/21 |

The browser matrix passed 63/63, and the separate HTTP test passed 1/1. The final run had zero failures, skips or flaky results.

- **Static validation.** Syntax checks passed for all three public JavaScript files, Stylelint passed for all three stylesheets, and HTML validation passed for eight served routes. All 22 bundled assets returned a successful response with the expected content type and a nonempty body.
- **Informational navigation.** The Resources and Search links reached their intended destinations, all four demo catalog links rendered the correct product pages, and guide and footer controls opened the expected information. The store locator rendered its empty state. The delivery information panel displayed demo postcode eligibility and linked to the public tracking form. A separate request to the manufacturer manuals link followed its redirect and returned HTTP 200. [Hasbro Australia product instructions](https://instructions.hasbro.com/en-au)
- **Browser and layout checks.** The tests detected zero uncaught JavaScript errors, error-level console messages, failed browser requests or HTTP 4xx/5xx responses. The checked pages and dialogs passed the horizontal overflow assertions. Screenshot review covered the homepage at all three viewport sizes and the collection and product pages on mobile across the three engines.
- **Accessibility.** Axe reported zero violations for the enabled WCAG 2.1 A and AA rules across 72 scans of five public page states and three dialog states over nine browser and viewport combinations. Keyboard checks covered the skip link, visible focus and dialog focus restoration, with reduced motion emulated. A separate admin sign-in skip-link check passed 9/9.

## Findings and fixes

- **WebKit skip-link focus.** The first expanded run passed 52 of 55 checks. All three failures came from the Windows WebKit keyboard run skipping the storefront skip link. An isolated probe showed that the runner skipped ordinary anchors during Tab navigation. An explicit `tabindex="0"` enabled keyboard access to the storefront and admin skip links. The targeted WebKit rerun passed 3/3. The suite uses direct focus to check the comparison link's focus indicator when the browser omits ordinary links from its Tab sequence.
- **Mobile search hint.** The 320 px WebKit collection screenshot showed clipped, low-contrast placeholder text. The shorter “Toy or gear” hint was fully visible in a follow-up screenshot. Its computed foreground against the white input background measured 6.70:1.

## GitHub Actions

The Linux `validate` job passed the JavaScript and CSS step and the served HTML and bundled-assets step. The workflow runs these static checks on branch pushes and on pull requests targeting `main`. [Successful run 3](https://github.com/Felix-Lin-Ho-Ching/ecommerce_store/actions/runs/47983058946)

## Coverage limits

No failures remain in the tested public demo paths. Native Safari, physical devices and manual assistive-technology checks remain unverified. The demo store directory had no entries, so generated directions links were outside coverage. Authenticated staff operations, live payments, order processing and distribution were outside the QA run.
