# Ecommerce store

New stores start with an empty catalog and a neutral name. Sign in at `/admin` and choose **Overview → Edit store name**. Review each variant under **US market → Product restrictions**. See the [current feature report](docs/STORE_FEATURES.md) and [operations guide](docs/OPERATIONS.md). Open **Launch & tasks** for setup, outstanding work and staff permissions. [Storefront Editor](docs/CMS_IMPLEMENTATION.md) supports private drafts and reviewed publications. [Paper Arc on desktop](docs/theme-desktop.png) and [mobile](docs/theme-mobile.png) show a fictional rebrand created in the dashboard.

The shop uses Python 3.12, SQLite and browser JavaScript. See [US market setup](docs/US_MARKET.md) for business details, delivery, tax and financial reporting. Existing Australian databases retain AUD. The optional legacy sample includes Hasbro product photos and an illustrative banner. Commercial clearance is outstanding for all 13 images. See the [asset licensing register](docs/ASSET_LICENSING_REGISTER.md).

## Project structure

| Path | Contents |
| --- | --- |
| `server.py` | Waitress production application, local demo server, storefront routes, JSON API and SQLite setup |
| `auth.py` | Token generation and credential hashing shared with offline recovery |
| `cms/` | Storefront Editor migration, version and media storage, content validation and rendering |
| `mcf/` | Amazon SP-API client, offline provider, approval checks, SQLite migration and background jobs |
| `catalog.json` | Optional legacy samples for isolated demo and regression tests |
| `public/` | Homepage, shop and admin page shells, browser JavaScript, stylesheets, photos and fonts |
| `templates/` | Shared storefront header, footer and dialog markup inserted by the Python server |
| `licenses/` | SIL Open Font License texts for the bundled fonts |
| `checks/` and `playwright.config.mjs` | Local static and browser checks |
| `requirements.txt` and `package-lock.json` | Pinned Python runtime dependency and locked Node development dependencies |

The legacy demo can be selected with `DEMO_SAMPLE_CATALOG=1` on a separate, disposable demo database. In that mode startup also updates legacy illustration references while preserving uploaded photos. Leave it off for your own shop. Turning it off preserves any products already stored.

## Preview

Create a virtual environment with Python 3.12, activate it, then install the runtime dependency and start the server. On Windows, use these commands in a VS Code Command Prompt terminal.

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
set DEMO_MODE=1
set STORE_MARKET=US
set DATABASE_PATH=work\us-demo.sqlite3
python server.py
```

If you manage Python with uv, use `uv venv --python 3.12 --seed .venv` to create the virtual environment. On macOS and Linux, activate it with `source .venv/bin/activate`. Run the same pip command and start with `DEMO_MODE=1 STORE_MARKET=US DATABASE_PATH=work/us-demo.sqlite3 python server.py`. Open `http://localhost:3000`.

### Furnished sample storefront

With the Python environment above active, run `python -m checks.cove_demo` and open [Cove & Clay](http://127.0.0.1:4331/). Use the demo sign-in shown on the [admin page](http://127.0.0.1:4331/admin). This separate US test store includes eight products, three collections, animated prints, editable storefront pages and a simulated checkout.

The launcher uses `work/mixed-gallery-demo.sqlite3` and preserves edits between runs. The sample catalog loads only into an untouched demo. Use fictional details and an email ending in `.test`. The [demo media](checks/cove/) stays outside the production package.

### Demo and customer data

The demo includes shipping zones and simulated payment. The server binds to IPv4 loopback. The `@foamfield.test` accounts below are public demo sign-ins. Demo staff seeding uses these accounts and ignores live staff environment variables. Use fictional names, addresses, emails and passwords you created for the demo. Treat the demo database as private because it saves information entered in forms.

Keep live databases, backups, exports, uploads and environment credentials outside the repository. Store local demo data under `work/`. Keep customer emails, addresses, private tracking links, order exports and request text out of commits, screenshots and shared logs.

New databases record their demo or live mode and startup rejects a mode mismatch. To retain a database created before this check, verify its provenance and take a private backup. Start once with `FOAMFIELD_LEGACY_DATABASE_MODE=demo` for a verified demo database or `FOAMFIELD_LEGACY_DATABASE_MODE=live` for a verified live database, matching `DEMO_MODE`. Remove the temporary setting after startup records the mode. Use a fresh demo database when the origin is uncertain. To reset a disposable demo, stop the server and remove the verified demo database and its SQLite sidecar files. Remove any demo copies separately if they are also disposable.

To create a fictional customer account, run `python -m checks.demo_invite shopper@example.test` from the repository root with the same `DEMO_MODE` and `DATABASE_PATH` settings as the demo server. Give the code privately to the participant. In **Account → Create an account**, they enter the same address, a new demo password and the invitation. The code expires after 30 minutes or after use. Issuing another code replaces the previous one for that address. The invitation-only demo route remains separate from registration by email.

The demo removes expired sessions and invitations and ages out support inquiries and newsletter records at startup and every 15 minutes while the server runs. All seven inquiry forms, newsletter signup and demo checkout require a fictional `.test` email. Use fictional details in every field. The support and newsletter cutoffs run from submission or signup. For existing newsletter entries with no timestamp, the first upgraded startup starts the retention period. Stop older server processes before upgrading a demo database.

| Demo setting | Default | Accepted values |
| --- | --- | --- |
| `FOAMFIELD_DEMO_CLEANUP_INTERVAL_SECONDS` | `900` | `1`–`86400` seconds |
| `FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS` | `90` | `1`–`3650` days |
| `FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS` | `30` | `1`–`3650` days |

### Restore a synthetic demo

**Never start the server on a raw backup.** A snapshot can still contain old passwords in hashed form, working links, contact details and records deleted later. A direct file copy bypasses credential invalidation. For a clean demo with standard sample logins, use a new database.

1. Use a trusted synthetic snapshot created with the SQLite backup API in a private directory. Close the backup and keep it unchanged. If WAL, shared-memory or journal files remain, make a new consistent backup. Keep all copies outside `public/` and separate from live data.
2. Set `DEMO_MODE=1`. Create the private destination directory first. Run `python -m checks.demo_restore work/backups/demo.sqlite3 work/restored/demo.sqlite3`. The destination must support hard links and have no existing database or sidecars at that name. The utility checks mode and integrity, locks **every** copied account, removes sessions and invitations, rotates order links and rebuilds the copy before publishing it. The original snapshot stays private and unchanged.
3. Keep the restored file offline. Reconcile later deletions, closures, role changes and withdrawals using independent records. Review previously published uploads and locations. If the intended access or data cannot be verified, leave the account locked or use a fresh demo.
4. For each approved existing fictional account, run `python -m checks.demo_reactivate work/restored/demo.sqlite3` in a private terminal. Enter the fictional email and a **new unique** password of 15–128 characters at the hidden prompts. The operator must verify the saved role first. The command only unlocks the selected account. It cannot check password reuse against discarded history. The sample staff passwords below stay disabled on restores.
5. Set `DATABASE_PATH` to the restored file, check retention settings and start the demo on loopback. Startup applies age cutoffs. Newly invited accounts use the normal invitation process. Reactivated customers can access new links in their order history. Guest links have no self-service reissue path. Protect and expire all copies separately. See [backup controls](docs/DATA_PRIVACY_REVIEW.md#sqlite-and-backup-controls).

### Walk through a fresh demo

First create a fictional product under **Admin → Products** and add stock under **Inventory**, or use the [disposable puzzle shop](docs/MANUAL_TESTING.md) with an example product already in stock.

1. In **Admin → US market**, add a local delivery zone for MA with a demo fee. Add an item to the cart and select local delivery with a fictional Boston address and ZIP `02108`.
2. Try a declined payment, then approve it and keep the private tracking link. You can also cancel and return to your saved cart. No payment credentials are required.
3. Open the [staff portal](http://localhost:3000/#staff) directly. Use `dispatch@foamfield.test` / `demo-dispatch` and assign the order.
4. In a separate browser session, use `driver@foamfield.test` / `demo-driver`. Mark it out for delivery, then record a delivery note or a failed attempt.
5. The tracking link shows payment and fulfillment status and history. Sign in to the account used at checkout to view recorded delivery notes and carrier details. A delivered order can submit a return request. Dispatch can issue a full refund.

For parcel orders, staff record the carrier and tracking number, then mark the parcel delivered. The application includes manual dispatch and carrier tracking entry.

## Catalog editor

Sign in as an administrator and select **Products → Add product**. Choose or type a category, upload a JPG, PNG or WebP photo, and enter price and details. The name “All” is reserved for the catalog filter. Photos and listings are saved in SQLite. Archiving a listing hides it from the shop and prevents a new checkout. Existing orders retain their original names and prices. Amazon eligibility and payment approvals remain separate.

## Store operations

For local QA explicitly set `DEMO_MODE=1` and `MCF_MODE=disabled`. Use fictional addresses ending in `.test`. The application never contacts SMTP or Stripe in demo mode. With the same environment and database, run the mailbox helper locally. Protect these single-use links like passwords.

| Journey | Where to start |
| --- | --- |
| Registration and recovery | Open **Account → Register by email** or **Forgot password?**. Run `python -m checks.mailbox shopper@example.test`. Open the resulting link privately and set a password within 30 minutes. Use **Profile & privacy** to save addresses, opt out or delete the account. |
| Employees | In **Admin → Employees**, invite a staff member, set the department and role, then open their mock email using the mailbox helper. Assign work after activation. The staff portal shows **My tasks**. Deactivation ends sessions. |
| Messages and marketing | Edit transactional templates or retry failed jobs in **Email**. Enter a newsletter address on the homepage and run `python -m checks.mailbox shopper@example.test newsletter` to get its confirmation link. After confirmation the command provides an opt-out link. **Marketing** manages campaigns, subscribers and public search metadata. |
| Orders and parcels | Configure percentage codes in **Discounts**. Use **Shipments** for paid parcels, **Local delivery** for assigned drivers and **Amazon MCF** only for approved mappings. Review returns, refunds and restocking in **Orders**. |
| Invoices and reports | Set explicit destination rules in **Tax & invoices** before checkout. Paid orders and refunds create private PDFs in the customer order history and admin dashboard. **Payments** checks provider totals. **Financials** holds prospective unit costs, UTC reports and CSV export. **Reports** retains the original order view. |

The [implementation and acceptance matrix](docs/FEATURE_STATUS.md) describes migration order and coverage. Review [deployment, credentials, backups and rollback](docs/DEPLOYMENT.md) before configuring any non-demo environment.

## US checkout and release status

Read the [61-item release report](docs/PRE_RELEASE_REPORT.md) and [gateway setup guide](docs/DEPLOYMENT.md#us-payment-gateways). The US storefront supports Authorize.Net AcceptUI and Stripe for approved ordinary goods. Use an isolated database for each environment. Local tests simulate provider replies.

## Stripe connection

Use the [deployment checklist](docs/DEPLOYMENT.md) for the full environment, merchant allowlist and event list. A separate database and HTTPS webhook are required for an authorized provider test. The order total is calculated in cents on the server. A reviewed checkout has a single-use key. Signed events check mode, session, currency and amount. Pending provider refunds retain a retry key and affect inventory only after success. Production authorization, payment acceptance and settlement reconciliation remain external.

## Amazon MCF

Read [Amazon MCF setup](AMAZON_MCF_SETUP.md) and [.env.example](.env.example) before configuring a provider. MCF is disabled by default. No seeded listing qualifies. Run `python -m checks.mcf_demo --us` for an isolated ordinary puzzle checkout on loopback port 4318. Admin → Amazon MCF contains the mapping, availability, reconciliation and cancellation controls. The [implementation report](docs/AMAZON_MCF_IMPLEMENTATION.md) lists changes, verification and launch dependencies.

Domestic checkout offers Amazon Standard only for fully eligible carts. It uses the estimated Amazon fee in the store currency and keeps FBA inventory separate from local stock. The free shipping threshold covers local and parcel methods. The Amazon client, optional shipment email and credentials require separate merchant verification. No real shipments or messages are part of the local tests.

## Reference feature audit

This historical comparison covers the optional sample theme. See the [current store report](docs/STORE_FEATURES.md) and [earlier audit](docs/ECOMMERCE_AUDIT.md).

| Public feature | Foam Field |
| --- | --- |
| Catalog, accessories, search, product details and comparison | Catalog categories, product views, text search and comparison. Staff manage listings, prices and photos. |
| Featured promotions and gift guide | Gift guide sorted by price and free shipping at the configured order threshold. Staff can create percentage codes for checkout. |
| Sign-in, cart and checkout | Customer accounts and order history, cart, and mock approval, decline, retry and cancellation. Hosted gateways require merchant configuration. |
| Shipping policies and eligibility | Parcel fees, postcode eligibility, free-shipping threshold and employee dispatch. Staff enter parcel tracking manually. |
| Return, repair and replacement support | Return requests, full and partial refunds, SKU-level restocking and a warranty inquiry that staff can review. No automatic replacement guarantee or repair logistics. |
| Product registration and product resources | Registration intake, manufacturer manual search, FAQ and play guides. |
| Content hub, company pages and newsletter | Editable pages, menus, sections, policies, reviewed publications and confirmed newsletter subscriptions. No press feed. |
| Training and trainer resources | Workshop requests and host applications. No booking calendar or attendance system. |
| Find a store | Staff-managed store directory with postcode and suburb search, opening hours and directions. Starts empty until staff publish locations. |
| Dealer, affiliate and restricted external purchasing programmes | Staff-reviewed retail and affiliate inquiries. Partner accounts, commission tracking and external purchase programmes are outside this preview. |
| Eligibility and support | The Foam Field demo uses postcode delivery eligibility and local toy support intake. |

The audit covers public navigation and features. The reference site's private checkout configuration, partner systems and internal operations are not available for inspection.

## Store admin

Open `/admin` and use the demo dispatcher account. Products contains the catalog and photo editor, and Variants lets you manage sellable options by SKU. Inventory includes available units, low-stock filtering and recorded adjustments. The original products start with 25 sample units per SKU. New products and variants start at zero unless you enter stock.

Orders and Local delivery provide searchable queues and order detail. Orders snapshot their item prices and SKUs, so later catalog edits do not rewrite order records. A mock approval deducts inventory in the same transaction as payment confirmation. Declined or cancelled mock checkout attempts never deduct inventory. A delivered order with an open return request supports quantity-based partial refunds, with optional restocking after inspection. Full refunds have a separate restock action.

Discounts creates percentage codes for checkout. Overview reports order totals net of refunds and exports transaction and fulfillment status to CSV. Inventory is tracked at a single stock location. Carrier label generation, provider inbox confirmation and merchant payouts remain external.

### Module 1 · Storefront Editor

Sign in as an administrator at `/admin?section=editor`. **Pages** also opens directly at `/admin?section=pages`. Back up existing databases before upgrading. Startup preserves older designs, uploads and revision history.

1. Under **Global Branding** configure the identity and shopping labels. Demo mode calls this tab **Branding**. **Start clean** replaces the working design, menus and pages if you are converting an older sample. Keep existing work by editing individual fields instead. Configure the header, navigation, announcement bar and footer.
2. Add, duplicate, hide or reorder sections and their blocks. Edit templates for collections, individual products, cart, checkout and accounts. Use **Make reusable** and **Add linked section** to synchronize content across pages. Open **Pages** to add informational, contact or merchant-approved policy pages. Choose **Publish with website** for each page you want to release.
3. Upload cleared images and H.264 MP4 videos in **Media Library**. Assign background video in **Banners** or add a **Video** section for an MP4, YouTube or Vimeo player. Set the alternative text, rights, permission record and source. Save the draft, then check desktop, tablet and mobile previews.
4. Demo mode uses **Apply to demo**. Production mode uses **Review & publish**. Compare the proposed version to the live design, inspect each page, confirm commercial permissions and merchant approval, then confirm publication. **Publication History** supports comparison, restoration to draft and reviewed rollback.
5. To launch later, use **Schedule this page** on a saved page or **Schedule website** in history. Confirm the displayed local time and UTC equivalent. Track or cancel pending releases in history.
6. **Undo** and **Redo** work on the current editing session. Automatic recovery keeps a private copy. **Save draft** creates a lasting shared version.

Production starts with a neutral storefront until an administrator publishes. Existing demo-only artwork stays unavailable in production. The [editor guide](docs/CMS_IMPLEMENTATION.md) covers migration, rollback, redirects, media and the local production test. Review the [deployment requirements](docs/DEPLOYMENT.md) separately. CMS configuration does not set the legal merchant identity, currency, taxes, delivery prices or product eligibility.

## Shopping pages and admin links

The storefront links to `/collections`, `/products/<id>`, `/cart`, `/checkout`, `/confirmation` and `/tracking`. Confirmation and tracking use a private order token. Checkout validates the US state and ZIP code or the legacy Australian postcode, shows eligible delivery methods and obtains a server-calculated quote. The server compares the quote with current prices, stock and discounts before creating the order. Demo approval and stock changes are transactional.

The admin includes Customers and Reports, plus order detail URLs that require an admin session. Drivers see only their active, assigned, paid local deliveries. Product galleries support bundled packaging photos and additional uploaded images. The Reports section includes stock and catalog related staff activity in the audit history and an order CSV export. Preview payments and refunds remain simulated. Live payments, automated email and live carrier services require separate merchant integrations.

## Development checks

Activate the Python 3.12 virtual environment and install `requirements.txt` first. Install Node.js 24.15 or a later 24.x release, then run these commands from the repository root.

```sh
npm ci
npx playwright install chromium firefox webkit
npm run check
npm run check:security
npm run check:mcf
python -m unittest checks.cms_checks checks.publishing_checks checks.store_checks checks.market_checks checks.operations_checks
python -m checks.rehearse
python -m pip install ruff==0.17.7 mypy==2.4.1 pip-audit==2.10.1 jsonschema==4.26.0
ruff check server.py auth.py store cms mcf checks
mypy --explicit-package-bases --check-untyped-defs --ignore-missing-imports server.py auth.py store cms mcf checks
python -m pip check
pip-audit -r requirements.txt
npm audit --audit-level=moderate
python -m checks.mcf_models
npm run build
```

In Windows PowerShell, use the `npm.cmd` and `npx.cmd` equivalents if script execution is disabled. On Linux, use `npx playwright install --with-deps chromium firefox webkit` if browser system dependencies are missing.

- `npm run check:static` checks syntax for the public JavaScript files and validates CSS with Stylelint.
- `npm run check:http` validates served HTML and asset responses without launching a browser. It checks image and font hashes against the [licensing register](docs/ASSET_LICENSING_REGISTER.md). Review the source, licence and hash together whenever a file changes. GitHub Actions runs this check and `npm run check:static` on branch pushes and pull requests targeting `main`.
- `npm run check:browser` includes the HTTP check and runs Playwright and axe on Chromium, Firefox and WebKit at 1440, 768 and 320 CSS pixels. It checks public storefront pages, admin sign-in, informational navigation, catalog links, keyboard focus, reduced motion and browser errors. The test server uses a fresh demo database on loopback.
- `python checks/security_checks.py` runs defensive HTTP, account, session, upload, logging, deletion and backup recovery checks with synthetic fixtures on an ephemeral loopback server. `npx playwright test --project=security` runs the Chromium privacy checks, which are also included in `npm run check:browser`.
- `npx playwright test --project=commerce` uses an isolated mobile shopper, desktop administrator, test-only mailbox pipe and a synthetic puzzle. The full browser command includes this test.
- `npm run check:cms` runs the demo and production publishing integration suites and both Chromium workflows. `npx playwright test --project=publishing` exercises the dashboard-only rebrand using a disposable loopback database, synthetic credentials and original artwork. It starts no external workers.
- `npm run check:mcf` runs offline Python integration tests. GitHub Actions also runs the backend security suite, pinned Amazon model checks, browser projects and build smoke test. `npx playwright test --project=mcf` selects the Chromium puzzle workflow from the full suite. [API schema validation](AMAZON_MCF_SETUP.md#contract-and-sandbox-testing) uses a separate development dependency.
- `npm run build` packages the Python runtime source, schema, templates, reviewed public file list and font notices into `dist/foamfield.zip` and smoke-tests the extracted demo and a separate deployment configuration with fictional settings. The archive includes images still awaiting publication rights.
- `npm run format` formats the HTML page shells, shared templates and CSS.

The [cross-browser QA report](docs/frontend-qa.md) records the latest test results, GitHub Actions run and coverage limits.

The [demo acceptance report](docs/DEMO_ACCEPTANCE_REPORT.md), [feature status](docs/FEATURE_STATUS.md), [security review](docs/SECURITY_REVIEW.md) and [data privacy review](docs/DATA_PRIVACY_REVIEW.md) record current coverage and limits. Add reviewed static storefront assets to `PUBLIC_FILES` in `server.py` when adding them to `public/`.

Review dependency changes separately. Update the Pillow pin in `requirements.txt` and verify it in a fresh Python environment. For Node tooling changes, update the relevant dev dependency in `package.json` and commit its lockfile update together.

### Frontend QA results

Run on 8 December 2026 against commit `6fdd500e091f1109d966ab37b4abe273c432eb89`. The local environment was Windows 11 x64 with Python 3.12.13, Pillow 13.0.0, Node.js 24.16.0, npm 11.13.0, Playwright 1.65.2 and Chromium 159.0.8154.6. The server used a fresh demo SQLite database on loopback.

| Check | Observed result |
| --- | --- |
| `npm ci` | Installed 50 packages from the lockfile |
| `npm run check:static` | Syntax checks passed for all 3 public JavaScript files. Stylelint passed for all 3 stylesheets. |
| Served HTML and assets | 1/1 HTTP test passed. HTML validation passed for 8 routes, and all 22 bundled assets returned successful responses with matching content types. |
| Chromium storefront suite | 5/5 passed at each of 1440 × 900, 768 × 1024 and 320 × 740. All 16 tests, including the HTTP check, passed in 15.7 seconds with zero skips or flaky results. |
| Catalog and gallery repeat run | `npx playwright test --grep "catalog controls" --repeat-each 5` passed 15/15 in 12.1 seconds. |
| Dependencies and secret scan | `npm audit` reported 0 vulnerabilities, `python -m pip check` found no broken requirements, and Gitleaks 8.30.1 reported 0 findings in the redacted Git history scan. |

Each viewport passed public page rendering and overflow checks, informational navigation, catalog search and gallery controls, and keyboard checks for the skip link, visible focus, dialog focus restoration and reduced motion. Axe reported zero WCAG 2.1 A or AA violations across the five public pages and three dialog states checked at each viewport.

This baseline covered the public demo in Chromium, including the admin sign-in screen.

## Git collaboration

1. In the local VS Code terminal, run `git status --short --branch` and `git fetch origin`. Review any local edits and switch to a development branch based on `origin/main` for the work.
2. Use ChatGPT to discuss requirements and review selected diffs. Give Codex the repository path, the branch and the acceptance criteria. Keep work in the same branch when switching between Codex and VS Code. Use one editor or agent at a time for overlapping changes.
3. Run the local checks and inspect `git diff`. Stage the intended files and review `git diff --cached` before committing. Use a descriptive commit message such as `Improve storefront keyboard navigation`.
4. Push with `git push -u origin <branch>` and share the GitHub branch or pull request for review. Use follow-up commits for review changes and keep the branch history intact.

## Local testing

Use the [US demo walkthrough and launch checklist](docs/MANUAL_TESTING.md) for a disposable two-unit checkout, staff fulfilment and a mixed-condition return.
