# Store feature status

See the [current feature report](STORE_FEATURES.md) and [operator guide](OPERATIONS.md) for migration 17. The [release report](PRE_RELEASE_REPORT.md) tracks all 61 spreadsheet tasks. The [original register](ECOMMERCE_AUDIT.md) and the evidence below describe earlier versions.

## 19 December 2026 · Owner-controlled parcel sales

| Row | Feature | Status |
| ---: | --- | --- |
| 67 | Flagged variants | Reviewed flagged products are sellable by store parcel when `SPECIAL_SALES_AUTHORIZED=1`. The default is off. Existing destination, age, service and SKU checks still apply. |

The owner switch covers every variant marked restricted, hazardous or adult-signature on the special, store or either route. Local delivery and Amazon MCF remain unavailable for those variants. For orders containing any flagged line, the store refuses Shippo label purchases. Enter tracking in **Shipments → Dispatch**. See [US product reviews](US_MARKET.md#product-reviews-and-launch-controls).

**15 December 2026 update.** See the [manual test plan and open launch checks](MANUAL_TESTING.md). Migration 12 adds checkout recovery, payment reviews, refund exceptions and guest receipt claims. Terminal Amazon shortfalls now support credits for missing units. Provider validation and commercial acceptance remain open.

Reviewed on 14 December 2026 for `dev/frontend-maintenance`. The [demo acceptance report](DEMO_ACCEPTANCE_REPORT.md) covers the isolated, non-transactional preview. The nine commercial acceptance decisions below remain with the merchant and providers. Separate MCF checks used synthetic orders, simulated payment, mocked providers and published API models. No live or authorised sandbox transactions, deployments or commercial acceptances were performed.

## Module 1 · Storefront customization

**Implemented and verified on loopback in both modes.** Administrators can replace the sample theme, edit the shared shell, arrange sections and blocks, configure responsive layouts, and author pages with stable identities, redirects and metadata. An administrator reviews the exact saved version, confirms rights and policy approval and publishes atomically. The live pointer persists across restarts. Demo application remains a separate action.

- [Implementation guide](CMS_IMPLEMENTATION.md) covers the additive schema, legacy snapshots, private media, approval gates and rollback.
- [Production integration tests](../checks/publishing_checks.py) check authorization, review expiry and reuse, concurrent edits, failure atomicity, page routes, asset protection and persistence.
- [Browser rebrand](../checks/publishing.spec.mjs) starts with a legacy draft and creates Paper Arc using the dashboard. See the [editor](theme-editor.png), [desktop](theme-desktop.png) and [mobile](theme-mobile.png) captures.
- [Demo integration](../checks/cms_checks.py) and [browser tests](../checks/cms.spec.mjs) retain the earlier editor, media, responsive layout and recovery coverage.

### Additional editor capabilities

| Dashboard capability | Local verification | Before launch |
| --- | --- | --- |
| Background video and MP4 uploads | A generated H.264 clip was uploaded, previewed and played on a mobile viewport. Tests cover pause, reduced motion, byte ranges and draft access. | Check merchant files, rights, posters, network performance and proxy limits. |
| YouTube and Vimeo | Tests verify allowed addresses, click-to-load behavior and player URLs using intercepted browser requests. | Confirm playback and embedding permissions with the actual videos. |
| Individual product layouts | The editor can fork a product template and reset it to the default. HTTP tests verify isolation. The browser exercised add to cart on a customized product. | Select layouts for the active catalog. |
| Checkout and account pages | Tests checked the customized checkout form, account sign-in, profile, order view and sign-out. | Confirm merchant copy and responsive layouts. Hosted payment fields remain provider-controlled. |
| Draft recovery and undo | The browser exercised undo, redo, reload and recovery in a new tab. Tests verify private copies and expiry. | Save a durable shared version before switching sessions. |
| Scheduled publication | Local tests exercised cancellation, a timed page launch, conflict handling, restart, a full release and asset rights rechecks. | Keep the server clock synchronized and check release outcomes. |
| Linked sections | Browser tests updated a notice across templates and detached a placement. Server validation rejects inconsistent copies. | Publish related changes together. |

Merchant review of rights and policy text remains necessary. Live providers, merchant configuration and hosting were outside this verification.
## Module 2 · US market and financial configuration

[US setup](US_MARKET.md) covers the administrator business profile, state and ZIP validation, domestic shipping zones, configurable sales tax and local reporting dates. New US stores use USD throughout checkout, Stripe events and reconciliation, invoices, credits, reports, transactional mail and Amazon Standard. Existing Australian databases retain AUD.

[US checks](../checks/market_checks.py) exercise server totals, stale quotes, market isolation, daylight saving boundaries, simulated Stripe events and mock Amazon orders. The [browser test](../checks/commerce.spec.mjs) connects the admin forms to a mobile checkout and financial report. External provider verification, approved tax configuration and deployment remain open.

## Commerce implementation and acceptance matrix

The new modules share [server routes](../server.py), [validated operations](../store/__init__.py), [administrator controls](../public/operations.js), [account dialogs](../public/app.js) and [store checks](../checks/store_checks.py). The [local walkthrough](../README.md#store-operations) uses fictional customers and mock providers. Migration numbers identify append-only entries in `store_migrations`. Startup holds a SQLite write transaction through these migrations. It preserves the existing CMS, MCF, orders and stock data. A failed step rolls back its batch.

| Module | Source and local evidence | SQLite migration | Production verification still needed |
| --- | --- | --- | --- |
| 1. Automated email | [Outbox](../store/mail.py) with subject and text templates, implicit TLS, mock transport, bounded retries, failed-job recovery and redacted delivery history. | 1 adds email_templates and outbox. | Confirm sender, actual inbox delivery, failures and bounce handling. SMTP acceptance alone cannot establish delivery. Amazon shipment mail keeps its own configuration. |
| 2. Customer accounts | [Accounts](../store/accounts.py) with expiring verification and recovery, throttling, profile and address book, [checkout autofill](../public/shop.js), order history and deletion. [Local mailbox](../checks/mailbox.py) is never served over HTTP. | 2 adds challenges, demo_key, profiles, addresses and throttle. | Verify mailbox access, retention and erasure policy. Deletion disconnects orders and removes the account. Financial and support records have a separate lifecycle. |
| 3. Employees | [Invitations, roles, activation, tasks and performance](../store/team.py) with server-side enforcement, staff recovery, activity and administrator audit. | 3 adds employees, tasks and bootstrap. 10 separates staff sign-ins from CMS change records. | Review role assignment, bootstrap identities and operator access. Statistics cover task completion and recorded driver deliveries. |
| 4. Manual shipments | [Parcel history](../store/parcels.py), corrections, exceptions, resumption, cancellation and delivery. Paid manual parcels use local inventory. Existing local driver and MCF routes remain separate. | 4 adds parcel_events. | Confirm real carrier recall before cancellation. External carrier labels and live polling are outside this manual process. |
| 5. Tax and invoices | [Rules and PDF generation](../store/tax.py) with inclusive and exclusive prices, seller and tax snapshots, owner-only or admin downloads, partial credits and monthly reports. | 5 adds tax_rules, order_tax and documents. | Merchant approval of jurisdiction coverage, taxability, seller identity, numbering, rounding and document content. No default rate. |
| 6. Payments | [Payment attempts and reconciliation](../store/payments.py), server-side discounts, signed webhook checks, failed and cancelled checkout, idempotent partial and full refunds and inspected returns. | 6 adds checkout_attempts, provider_events, refund_attempts, reconciliation and payment_environment. | Use separate approved Stripe test and live accounts. Review unlinked sessions, out-of-band refunds and mismatches manually. |
| 7. Financial reporting | [Financials](../store/finance.py) calculates store-local US or legacy UTC daily, week-to-date, month-to-date and custom reports from invoice and credit dates. Includes product sales, current inventory, estimated gross profit, reconciliation and CSV. | 7 adds costs, sale_costs and the document date index. | Configure unit costs before checkout. Unknown costs suppress estimated profit. Gross profit excludes processing, shipping expenses and overheads. Verify payouts against bank statements separately. Legacy sales remain in Reports. |
| 8. Search and marketing | [Metadata and consent](../store/marketing.py) with product JSON-LD, canonical and social metadata, sitemap, robots rules, confirmation, campaigns and withdrawal. | 8 adds seo, consent, consent_log and campaigns. Legacy newsletter entries remain unconfirmed. | Verify the public origin, crawler access, consent text, sender identity, suppression and retention policy. |
| 9. Infrastructure | [Configuration, monitoring and recovery](../store/ops.py) and [operator guide](DEPLOYMENT.md). The deployment build is exercised with synthetic settings. | 9 adds maintenance and recovered_customers. | Prove TLS, proxy limits, encrypted storage, external backup retention, restore time, worker monitoring and rollback on the target host. |
| 10. Acceptance | [Browser journey](../checks/commerce.spec.mjs), [isolated fixture](../checks/commerce_demo.py), Python integration and migration checks, [build](../checks/build.py) and [CI](../.github/workflows/frontend-static.yml). | Tests fresh startup, existing data, rollback, restart, mode isolation and restoration. | Authorized staging, provider validation and owner acceptance remain open. |

### Earlier local acceptance results for Module 1

The final Windows run passed 91 Python tests with zero failures (18 commerce, 25 security, 18 CMS and 30 Amazon MCF). Playwright passed 76 tests with zero failures (63 public storefront checks across three engines and three viewport sizes, seven security, two MCF, two CMS, one HTTP and one end-to-end commerce test). The new workflow pairs a mobile customer with a desktop administrator. The [Financials screenshot](commerce-financials.png) shows the simulated return after restocking. The [rendered invoice](commerce-invoice.png) uses a synthetic rate and issuer.

All seven pinned Amazon model responses validated. Ruff, mypy on 37 Python files, JavaScript syntax, Stylelint and the extracted 67-file package smoke tests passed. npm audit and pip-audit reported no known vulnerabilities at the time of the run. The package imported with both demo and synthetic Stripe test settings. These checks made no provider transactions. See [test commands](../README.md#development-checks).

## Outstanding commercial requirements

| Requirement | Actual implementation | Available evidence | What remains before acceptance |
| --- | --- | --- | --- |
| 1. Comprehensive employee management | Staff invitation, activation, offboarding, password recovery, departments, role changes, assignments and audit implemented. | [Staff module](../store/team.py) and access checks. | Verify staff onboarding, permission review and operator procedures. |
| 2. Manual shipment management | Paid parcels and local dispatch implemented. | [Shipment records](../store/parcels.py) and browser return journey. | Verify carrier handling, corrections and delivery evidence. |
| 3. Amazon Multi-Channel Fulfilment | **Implemented locally, provider acceptance open.** US and AU Standard checkout, separate FBA inventory, reviewed ordinary toy mappings, paid-order jobs, partial shipments, tracking, cancellation and reconciliation. Disabled by default. No bundled product qualifies. | [Client](../mcf/spapi.py), [worker](../mcf/service.py), [dashboard](../public/admin.js), [mock tests](../checks/mcf_checks.py), [Chromium workflow](../checks/mcf.spec.mjs) and [model checks](../checks/mcf_models.py). | [Setup and acceptance](../AMAZON_MCF_SETUP.md) require merchant and product approval, credentials, matching inventory and authorised tests for AU fee and availability, status changes, failures and recovery. Verify operational handling of shortfalls and refunds. |
| 4. Automated email notifications | Local queue, templates, SMTP and retries implemented. | [Mail worker](../store/mail.py) and mocked transport. | Approve provider, sending domain and actual message delivery. |
| 5. Public customer registration | Email verification and password selection implemented separately from private demo invitations. | [Browser registration](../checks/commerce.spec.mjs). | Complete identity, recovery, privacy and abuse review in staging. |
| 6. Payment gateway verification | **Source present, provider unverified.** Stripe checkout, webhook and refund handlers exist. Demo outcomes are simulated. | [Server](../server.py), [configuration notes](../README.md#stripe-connection) and [synthetic signed webhook tests](../checks/mcf_checks.py) for amount, live flags and replay. | Merchant eligibility and approval, isolated provider test account, protected credentials, HTTPS webhook and evidence for success, failure, replay handling, refunds, receipts, tax and reconciliation. |
| 7. Production infrastructure | Runtime safeguards and SQLite recovery tools implemented. | [Deployment guide](DEPLOYMENT.md). | Verify production hosting, monitoring, restore and rollback. |
| 8. Image publication rights | **Blocked.** All 13 WebPs lack documented commercial clearance. Three font licences verified. | [Asset licensing register](ASSET_LICENSING_REGISTER.md) records hashes, attribution limits, font sources and inline artwork. HTTP checks verify file identity. | Rightsholder grants or cleared replacements for each image, removal of unused uncleared files, brand and inline artwork review, upload controls and owner sign-off for the actual release. |
| 9. Commercial acceptance testing | **Outstanding.** The isolated demo passed its own acceptance scope. | [Demo acceptance](DEMO_ACCEPTANCE_REPORT.md#regression-results), [frontend QA](frontend-qa.md) and [defensive checks](SECURITY_REVIEW.md). No commercial test run or owner sign-off. | Agree acceptance criteria and obtain provider approvals and a representative staging environment. Verify complete customer, staff, payment, fulfilment, return, email, privacy, accessibility and recovery journeys. Record failures, retests and owner sign-off. |

## Completed and verified in the demo

| Feature | Verified behavior |
| --- | --- |
| Storefront and public navigation | The homepage, collections, product pages, guide and footer dialogs, tracking entry, and public admin sign-in render across Chromium, Firefox and WebKit at three sizes. HTTP checks cover eight served routes and 24 bundled assets. |
| Catalog, search, comparison, gift guide and gallery | The browser checks cover seeded product links, search and category controls, comparison and gallery images. The demo upgrades known legacy image references, preserves uploaded images and advertises packaging assets that can be served. |
| Cart navigation and keyboard focus | Adding an item and removing the last item work in the browser. Focus moves to Keep shopping after removal. The catalog and current-page cart work with browser storage writes blocked. |
| Authentication and read-only tracking | Local invitation-gated customer enrollment, sign-in, session expiry, role boundaries and private tracking responses are covered by defensive checks. The tracking form supports old and current links and offers a retry for an unknown code. |
| Informational intake and store locator | Support, product registration, workshops, host, dealer, affiliate and warranty forms accept synthetic submissions. Protected staff views control access. Newsletter intake stores an address locally. Store search and directions URL construction are covered with fixtures. |
| Demo privacy and recovery | Scheduled and startup cleanup apply the configured support and newsletter cutoffs. Tests cover rollback, retry, mode isolation, log redaction, locked restored accounts, revoked sessions and invitations, rotated tracking links and selective offline reactivation. |
| Dispatcher media controls | Defensive checks verify authorization, image normalization, archived database photo access and the allowlist for bundled assets. |

## Implemented with verification or broader workflow still open

| Feature | Repository capability and remaining evidence |
| --- | --- |
| Staff catalog editor, variants, stock and discount screens | A browser creates a synthetic puzzle, receives stock and sells it. Validate the merchant catalog and eligibility decisions before launch. |
| Checkout quote and simulated orders | Server-side pricing, eligibility, simulated payment outcomes and stock reservation are implemented. A local MCF puzzle checkout reached simulated shipment tracking. Commercial transactions and broader checkout coverage remain open. |
| Dispatcher queues, local delivery, parcels, returns and refunds | Mock delivery, returns, partial and full refund and restock run end to end. Carrier operations and replacement logistics require separate acceptance. |
| Reporting, customer directory and audit | Financial totals and CSV export are tested locally. Verify expenses, bank settlement, retention and reporting periods with the merchant. |
| Workshops, partner inquiries and newsletters | Newsletter opt-in, opt-out and campaign queuing are covered. External delivery, booking, attendance, partner accounts and commissions remain separate. |

General tracking-link expiry and revocation, broader retention and deletion, and reconciliation of later changes during production recovery remain open. See the [data privacy review](DATA_PRIVACY_REVIEW.md) and [security review](SECURITY_REVIEW.md).
