# Amazon MCF implementation report

13 December 2026 · `dev/frontend-maintenance` · Local changes based on `b42327f`

**Release status** — Offline verification only. The default configuration has no approved products. No live or authorised sandbox access, payment, shipment, email delivery or deployment was performed. All [nine commercial requirements](FEATURE_STATUS.md) remain open.

## Implemented flow

1. An operator reviews an ordinary toy variant against a merchant SKU, ASIN and exact title. A dispatcher separately enables that private approval. Inventory sync verifies the identity, condition and fulfillable quantity. Seeded listings cannot qualify.
2. Eligible carts can select Amazon Standard. The store validates AU delivery fields, requests an estimate and rechecks the reviewed fee and cart before payment. FBA stock stays separate from local stock.
3. A verified payment moves the fulfilment record from awaiting payment to a queued job. A live Stripe webhook requires the stored checkout session, valid signature, correct currency and total, a payment reference and live flags. Demo payments remain isolated. The worker rechecks the permit, stock, address, fee and paid state before submitting.
4. One reference links the storefront and Amazon. Leased jobs reconcile uncertain submissions by that reference, bound repeat attempts and preserve sync requests made during refresh. The dispatcher can cancel or reconcile. Rejected cancellation requests leave shipment polling active.
5. The linked account shows packages, item quantities, carriers and tracking numbers. The guest link retains limited status. The store had no outbound email service, so the new shipment outbox supports optional TLS SMTP delivery. The default is off.

## Files created

| Files | Purpose |
| --- | --- |
| [Configuration template](../.env.example), [setup guide](../AMAZON_MCF_SETUP.md), [this report](AMAZON_MCF_IMPLEMENTATION.md) | Mode separation, secret names, operator setup, tests and limitations |
| [mcf/__init__.py](../mcf/__init__.py), [config.py](../mcf/config.py) | Package, merchant configuration and private toy approvals |
| [spapi.py](../mcf/spapi.py), [contracts.py](../mcf/contracts.py), [mock.py](../mcf/mock.py) | LWA and SP-API transport, order and estimate contracts, local simulation |
| [service.py](../mcf/service.py), [schema.sql](../mcf/schema.sql) | Mapping, inventory, worker, dashboard operations, mail and migration |
| [mcf_checks.py](../checks/mcf_checks.py), [mcf_models.py](../checks/mcf_models.py) | Synthetic HTTP and provider tests, pinned model validation |
| [mcf_demo.py](../checks/mcf_demo.py), [mcf.spec.mjs](../checks/mcf.spec.mjs) | Isolated demo and Chromium checkout test |
| [build.py](../checks/build.py) | Runtime ZIP packaging, extraction and smoke checks |

## Files modified

| Files | Changes |
| --- | --- |
| [server.py](../server.py) | Startup migration, inventory display, checkout, verified payment hook, protected administration, account and worker integration |
| [public/app.js](../public/app.js), [shop.js](../public/shop.js), [admin.js](../public/admin.js) | Categories, shipping review, disclosure, order tracking, refunds and MCF dashboard |
| [.gitignore](../.gitignore), [package.json](../package.json), [playwright.config.mjs](../playwright.config.mjs) | Private file exclusions, migration inclusion, test and build commands, dedicated Chromium project |
| [checks/security_checks.py](../checks/security_checks.py), [serve.py](../checks/serve.py) | Shared isolated fixture, temporary application files and environment cleanup |
| [GitHub Actions](../.github/workflows/frontend-static.yml) | Backend, pinned model, browser and package checks on branch pushes and pull requests targeting main |
| [README](../README.md), [feature register](FEATURE_STATUS.md), [privacy review](DATA_PRIVACY_REVIEW.md), [security review](SECURITY_REVIEW.md) | Setup, evidence, outstanding requirements and handling of linkable records |

## Database and recovery

Server startup runs the additive [SQLite migration](../mcf/schema.sql). It creates eight tables and two indexes if absent. Existing orders are never enrolled automatically.

| SQLite objects | Purpose |
| --- | --- |
| `mcf_mappings`, `mcf_orders` | Enabled permit digests, inventory, stable order references, lines, fee, phase, cancellation and package state |
| `mcf_quotes`, `mcf_expiry` | Short-lived hashes of the reviewed cart, destination and mappings. The server consumes each estimate once. |
| `mcf_checkouts`, `mcf_jobs`, `mcf_due` | Hashed checkout replay keys, scoped queue, lease expiry and due-time index |
| `mcf_log`, `mcf_mail`, `mcf_mock` | Sanitised event history, deduplicated shipment events and offline provider state |

Use a private pre-upgrade backup. Reconcile all provider activity before restoring a live queue. Restored demos block Amazon checkout, pending MCF payment approval, administrative operations and worker startup. See [troubleshooting and recovery](../AMAZON_MCF_SETUP.md#troubleshooting-and-recovery).

## Verification on 13 December 2026

Runs used Python 3.12.13 and Node.js 24.16.0 on Windows. All shopper and seller data in the tests was synthetic.

| Check | Final result |
| --- | --- |
| `npm run check` | Public JavaScript syntax and Stylelint passed. 73/73 Playwright tests passed across the HTTP, storefront, security and mock MCF projects. The new checkout test runs on Chromium. |
| `python -m unittest -v checks.mcf_checks checks.security_checks` | 55/55 passed, including 30 MCF and 25 defensive tests. The MCF tests blocked actual Amazon transport and used mock payment and email services. |
| `python -m checks.mcf_models` with `jsonschema` | Seven cases passed for six operations, including both successful create responses, against the [pinned Amazon models](https://github.com/amzn/selling-partner-api-models/tree/d2f82d9afd02b18f3ba8ac9c4773b06a3475eb01/models). |
| `ruff check server.py auth.py checks mcf` | Ruff 0.17.7 passed. |
| `mypy --explicit-package-bases --check-untyped-defs --ignore-missing-imports mcf server.py auth.py checks` | mypy 2.4.1 passed on all 17 Python files. Untyped external dependencies remain outside coverage. |
| `npm run build` | Packaged 41 runtime files in `dist/foamfield.zip`. ZIP integrity, extraction, temporary database startup, public files, catalog, page rendering and mock dashboard checks passed. The package includes the original uncleared demo images. |

The Chromium test captures the [dispatcher’s order and tracking view](mcf-orders.png) and [cancellation with synchronisation history](mcf-cancellation.png). Both show a temporary mock database.

## Commercial dependencies

The authorised merchant must verify roles, LWA authorisation, account and SKU identity, eligible FBA stock, AU availability, fees, tracking, cancellation and reconciliation in Amazon’s sandbox. Production additionally requires merchant sign-off, live payment verification, private credentials, an approved hosting and recovery process, and cleared images. SMTP sender approval and real delivery tests remain open. US and UK sandbox settings support inventory only. Mixed delivery methods in one order, international checkout and automatic financial adjustments for shortfalls are outside this implementation. The [setup guide](../AMAZON_MCF_SETUP.md) documents the operator decisions and safety checks.
