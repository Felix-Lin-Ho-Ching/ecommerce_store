# FOAMFIELD demo acceptance report

Reviewed on 10 December 2026 on `dev/frontend-maintenance`. The review started at `ec82764c664b8e1813d5b4e41aed19a6a90e1e2b`, ten commits ahead of `main`. The acceptance scope was the non-transactional loopback demo, using fresh synthetic fixture databases and read-only or intercepted tracking responses.

The corrected branch is ready to freeze for the isolated demonstration. Public release still depends on image reuse rights, hosting controls and commercial verification. The [feature status](FEATURE_STATUS.md) records which capabilities are verified and which require further evidence.

**12 December follow-up.** The results below describe the 10 December acceptance run. The [recovery and access review](SECURITY_REVIEW.md#12-december-recovery-and-access-review) supersedes the password and tracking-link limitation for restores made with the updated demo utility. The [asset licensing register](ASSET_LICENSING_REGISTER.md) records the current publication holds. Commercial acceptance remains open.

## Findings and corrections

| Area | Observed defect and correction |
| --- | --- |
| Tracking navigation and input | The tracking form put unrelated entered text in the URL, and the return form treated a current tracking URL as the token. Both now use one parser for current links, older `?track=` links and bare codes. Malformed input stays in the form, and a missing lookup offers a retry. The browser test intercepted the return request and verified the extracted code. |
| Browser storage | A storage write error prevented collections from rendering. Catalog rendering and the current-page cart now work when persistent storage is blocked. The cart depends on browser storage to survive navigation. |
| Keyboard focus | Removing the final cart item discarded keyboard focus. Quantity buttons now identify their products and focus moves to a remaining quantity control or Keep shopping. |
| Dispatcher input and database resources | A non-string variant ID reached SQLite binding and produced HTTP 500. It now returns 400. A failed SQLite connection setup now closes its connection. Normal request, worker and restore connections are explicitly closed, and a failed cleanup transaction rolls back. |
| SQLite recovery | The utility accepted a missing destination database alongside an old WAL. It now rejects destinations with existing main, WAL, shared-memory or rollback-journal files before copying and rechecks before publication. The regression checks verify that rejected sidecar files are preserved. |
| Catalog images | Earlier demo databases could still show the original illustrations as product photos. Startup replaces only the four matching legacy demo paths and preserves staff edits and uploaded photos. Catalog packaging links now use the same canonical-file and allowlist check as the static route, so an extra file cannot produce a broken gallery link. |
| Public presentation and notices | The header identifies demo prices and delivery areas. Newsletter, workshop, partner and About copy describe local demonstrations or intake. The privacy dialog shows the configured retention periods, their start events, cleanup timing and the separate treatment of backups. The footer distinguishes manufacturer photo credit from the illustrative banner. |
| Unused code | Removed the obsolete modal product detail and search paths. Product URLs and the collections search provide the active public entry points. |

## Privacy and isolation verification

- Cleanup removes only expired sessions and invitations, aged newsletter records, and aged `support` requests with their status rows. The exact cutoff is inclusive. Newer rows and an older warranty fixture survived repeated runs. The worker rejected a live-marked fixture, emitted a fixed diagnostic during an injected failure, and retried while idle. An injected deletion failure rolled back prior deletes in the same transaction.
- The restore exercised a separate synthetic snapshot created with SQLite’s backup API. The source bytes were preserved. The restored demo rejected expired and formerly valid sessions and invitations, accepted new credentials, and reapplied the retention cutoff at startup. The fixture passed the database integrity check. [SQLite backup API](https://sqlite.org/backup.html)
- The normal CLI was checked with a disposable database and a temporary port. Its only listener was `127.0.0.1`. It reported the configured two-day support and four-day newsletter periods. Separate checks verified mode markers, public-file denials and omission of synthetic personal data and credentials from application diagnostics. The prior backup access checks on protected Windows and Linux fixtures are recorded in the [data privacy review](DATA_PRIVACY_REVIEW.md#sqlite-and-backup-controls).

## Catalog and image provenance

- The Commander RD-6 rotating drum, Eaglepoint RD-8 detachable scope and barrel, Motoblitz CS-10 motorized and air-powered modes, and 20-dart refill were checked against manufacturer material. Prices, stock and eligible postcodes are sample data. [Commander](https://consumercare.hasbro.com/en-us/product/nerf-elite-2-0-commander-rd-6-blaster-12-official-nerf-darts-6-dart-rotating-drum-built-in-customizing-capabilities/C32885B4-9F6A-4831-8126-B86BD90455B5) · [Eaglepoint](https://instructions.hasbro.com/en-gb/instruction/nerf-elite-2-0-eaglepoint-rd-8-blaster-8-dart-drum-detachable-scope-and-barrel-16-nerf-darts-bolt-action) · [Motoblitz](https://instructions.hasbro.com/en-us/instruction/nerf-elite-2-0-motoblitz-cs-10-blaster-motorized-10-dart-blasting-airblitz-6-darts-at-once-clip-22-elite-darts) · [20-dart refill](https://consumercare.hasbro.com/de-de/product/nerf-elite-2-0-20-dart-refill-pack-includes-20-official-nerf-elite-2-0-darts-compatible-with-all-nerf-elite-blasters/49772925-864E-4A30-A7F5-8C44BCD4D42F)
- All 13 bundled WebP images decoded and were visually reviewed. The four `*-hasbro.webp` main catalog photos have manufacturer credit. The four `*-packaging.webp` files depict the corresponding packages, with original source and reuse permission unverified. The banner and four legacy illustrations have unverified creator and license provenance. Bundled font licenses are recorded in `licenses/`. Commercial publication needs asset-level permission evidence or replacements with cleared rights. [Hasbro permissions request](https://docs.hasbro.com/upload/legal/intellectualpropertyform.pdf#page=1)
- The manufacturer manuals link followed its redirect to the Australian instructions site and returned HTTP 200. The store locator test checked the generated Google Maps URL using fictional data and intercepted the local listing request. [Hasbro Australia instructions](https://instructions.hasbro.com/en-au)

## Regression results

| Check | Result |
| --- | --- |
| `npm run check` | JavaScript syntax and Stylelint passed. Playwright passed 69/69 with zero failures or skips. The total includes 63 storefront checks across three browsers and three viewports, 5 Chromium security and regression checks, and 1 HTTP contract check. |
| HTTP contract | 1/1 passed within Playwright. Eight served HTML routes and 22 bundled assets passed validation. |
| `python checks/security_checks.py` | 20/20 passed. Existing checks were extended for exposed retention settings, invalid staff input, legacy image references, publication rules and restore sidecars without adding Python cases. |
| Targeted regressions | Both new Playwright cases reproduced defects against the starting implementation and passed after the corrections. Existing matrix cases also cover the cart keyboard and privacy-dialog corrections. |

## Remaining limitations and dependencies

- Native Safari, physical devices, manual assistive-technology review and the full authenticated administration workflows remain unverified. Automated axe checks cover selected WCAG 2.1 A and AA rules.
- Backup access checks and restoration used disposable fixtures. A separate synthetic login probe confirmed that restoring a snapshot can bring back a password replaced after backup. The snapshot also retains bearer tracking tokens for restored orders. A deployed recovery policy needs to reconcile later password changes, account closures and deletion requests. Hosting encryption and keys, deployed permissions, proxy logs and backup expiry still require operator evidence. [Data privacy review](DATA_PRIVACY_REVIEW.md) · [Security review](SECURITY_REVIEW.md)
- Payment, simulated order processing, refunds and fulfillment transactions were outside this acceptance scope. Commercial gates include Amazon MCF, comprehensive employee management, email notifications, public registration, merchant payment testing and provider approval. [Feature status](FEATURE_STATUS.md)
