# Store feature review before migration 13

**Historical baseline.** This review predates the shopping fixes, owner tools and automation. Use the [current feature report](STORE_FEATURES.md) for what is implemented today. The counts below are preserved for comparison.

16 December 2026 · US storefront · Private testing can begin

Use the [manual walkthrough](MANUAL_TESTING.md) with fictional data. Keep the store private. Local checks do not establish production readiness.

## What to do first

1. **Set the store identity.** Open Admin → Overview → Edit store name. Set the name, optional title suffix, logos, colours and shopping text. Save a draft and preview it. Use Apply to demo locally. For an older custom page title, open Marketing → Search and social metadata → Home → Use storefront title.
2. **Prepare one representative product.** Add a category, approved images, options, cost, stock and price. Saving a product can list it immediately. Work privately. Scheduled page publishing does not control listing dates.
3. **Test the service you intend to offer.** Check a served address and an excluded address, shipping and tax examples, discounts, guest recovery, cancellation, delivery, damaged returns and a support request. Record expected and actual results. Make a manual plan for delays, lost parcels and inventory exceptions.
4. **Close operational gaps.** Assign owners for real policies, sender and inbox tests, staff access and recovery, monitoring, offsite backups and a restore drill. Review product evidence and the intended sales area. Rehearse on the final host.
5. **Defer provider work.** External payments and banking remain untested. Review payment and payout handling separately when access exists. Verify Amazon only if that channel is used.

## Scope and counts

| Scope | Checks | Local | Partial | Missing | Setup | Verify |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Outside dedicated payment checks | 121 | 40 | 43 | 22 | 10 | 6 |
| Complete feature register | 131 | 41 | 48 | 23 | 11 | 8 |
| Overlapping merchant tasks | 39 | 17 | 11 | 10 | 1 | 0 |

The first row removes the eight gateway items in area 06 and the two processor-specific limits in 05.05 and 05.06. Operational questions about cancellations, refunds and stock still matter. The 39 merchant questions overlap the register. The 28 original launch checks remain open pending merchant or operator evidence. Conditional checks, including Amazon and promotions, apply only when those services are used.

**Local** means the named capability exists in code and has local evidence. **Partial** identifies remaining work within that capability. **Missing** means there is no dedicated workflow. **Setup** covers merchant or operator configuration and procedures. **Verify** means a local implementation needs external or production acceptance. These are unweighted findings. A missing optional feature does not automatically delay launch.

This review compares the earlier c2b9586 register with the development branch, including the admin changes in this revision. Evidence includes code inspection, 114 backend tests, 79 browser tests, static checks, package smoke tests and 14 model examples. The automated tests use isolated data. They are not individual acceptance tests for every row. No external transaction, bank connection, live shipment, mailbox delivery or production deployment was performed.

The configured primary administrator can manage merchant-facing controls and cannot be demoted or disabled by another administrator. Customer registrations remain customers. Other invited administrators still have broad access. Hosting, credentials, payment approvals, checkout validation, order history and signed records stay outside the content editor.

## Optional scope to decide later

Consider product reviews, gift cards or store credit, wishlist and saved cart sync, customer restock alerts, bundles, recurring purchases, advanced promotions and marketing analytics if they fit the business. For physical goods, prioritise reliable product setup, fulfillment, returns and support first.

## Feature register

### 01 · Storefront customization & CMS

[cms/content.py](../cms/content.py) · [cms/render.py](../cms/render.py) · [public/cms.js](../public/cms.js) · [checks/cms_checks.py](../checks/cms_checks.py) · [checks/publishing.spec.mjs](../checks/publishing.spec.mjs)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 01.01 | Brand and layout | Local | Website name, suffix, logos, favicon, nine shopping labels, colours and spacing are editable. Use Marketing to remove a custom search title that takes priority. |
| 01.02 | Home sections and blocks | Local | The editor can add, reorder, duplicate, hide and link sections. A blank store starts with a single Shop section. |
| 01.03 | Navigation and footer | Local | Header, menus, announcements, mobile navigation, footer groups, contact links and social links are editable. |
| 01.04 | Pages and redirects | Local | Pages support stable IDs, drafts, visibility, slugs, redirects and search metadata. Check final links after replacing sample pages. |
| 01.05 | Media and usage rights | Local | The media library records sources, usage rights and alternative text. Visible media is checked on publication. The merchant still needs evidence for actual assets. |
| 01.06 | Draft, compare, review, publish and rollback | Local | Private drafts, previews, version comparison, review, publication and rollback are available. Check any linked products separately. |
| 01.07 | Entire storefront customization | Partial | Individual product layouts, checkout and account layouts, shopping labels, MP4, video embeds, linked sections and recovery work locally. Tracking layouts, some system messages and checkout logic remain fixed. |
| 01.08 | Policies and launch review | Partial | A publication review asks for policy and rights approval. Write, approve, link and check the final shipping, returns, privacy and contact pages. A checkbox cannot verify their content. |
| 01.09 | Product publishing and references | Partial | Saving a product can list it immediately. Add private product drafts, per-photo rights records and checks for links affected by archiving. CMS rollback covers design separately. |
| 01.10 | Scheduling, editor role and independent approval | Partial | Timed page and site publication, cancellation and conflict checks exist. A separate editor role, independent approval and review notifications remain open. |
| 01.11 | Accessible merchant content | Partial | Automated accessibility checks cover examples. Check the actual colours, alt text, error messages and keyboard and screen reader experience on the finished site. |

### 02 · US market & business settings

[store/market.py](../store/market.py) · [public/operations.js](../public/operations.js) · [checks/market_checks.py](../checks/market_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 02.01 | US database and USD binding | Local | The market and currency are bound to the database. Existing Australian stores retain AUD. Switching to the US requires a separate store. |
| 02.02 | Seller identity and time zone | Local | The US market dashboard stores seller information and time zone. Enter the actual business details before using it for real orders. |
| 02.03 | US display and quoting | Local | US test orders use USD and local reporting dates. Test your actual destinations and prices separately. |
| 02.04 | Address quality and territory coverage | Partial | State and ZIP rules catch format and zone issues. Carrier address correction, unit handling and any additional destinations need review. |
| 02.05 | Domestic zones and revisions | Local | The US market dashboard manages shipping zones and revisions. A changed quote must be reviewed again. |
| 02.06 | First-run readiness | Partial | The admin overview links to setup screens. A single check of seller, tax, rates and approved items by destination is missing. |
| 02.07 | Migration and unified business settings | Missing | No guided transfer between markets or unified profile for customer-facing, returns, invoice and sender identities. Only plan a migration if moving existing data. |
| 02.08 | Sales footprint and legal ownership | Setup | Record who sells the goods, where stock is held and which areas are served. Confirm the merchant’s registrations and sale scope separately. |

### 03 · Product & inventory management

[server.py](../server.py) · [public/app.js](../public/app.js) · [public/admin.js](../public/admin.js) · [checks/commerce.spec.mjs](../checks/commerce.spec.mjs)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 03.01 | Listings, variants and galleries | Local | Administrators can create and archive listings and change photos, variants, prices, SKUs and stock. A new shop has no example products by default. |
| 03.02 | Categories and merchandising | Partial | Custom categories and category links work, including in the shopper filter. Add independent collections, attributes, variant-specific media or manual ranking if needed. |
| 03.03 | Stock ledger and adjustment | Local | Stock adjustments by SKU record a reason and history. The dashboard flags low stock. Check initial quantities and costs against a physical count. |
| 03.04 | Reservation lifecycle | Partial | Local reservations, expiry, retries and operator review exist. Verify stock after an interrupted or ambiguous checkout and reconcile before releasing a hold. |
| 03.05 | Bulk catalog and replenishment | Missing | Catalog imports, bulk editing, purchase orders, reorder notifications and multi-location stock counts are absent. Individual editing works. |
| 03.06 | SKU changes after sale | Local | Editing the SKU of a sold variant is blocked. Create a separate variant for a different item. Review any older records where SKUs were previously reused. |
| 03.07 | Stop-sale and recall traceability | Partial | Archiving blocks new sales and rechecks block dispatch of inactive stock. Lot tracking, quarantine, affected-buyer lists and a recall workflow are still missing. |
| 03.08 | Pack, scan and verify | Missing | No separate packing verification, barcode checks or packing slips. Use a manual pick and check process if parcel volume is small. |

### 04 · Customer registration & accounts

[store/accounts.py](../store/accounts.py) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 04.01 | Registration and password recovery | Setup | Verification, account creation and password reset exist. Connect the sender and test receipt, expiry and reuse with a controlled inbox. |
| 04.02 | Login, logout and profile | Local | Sign-in, sign-out, profile changes and stored addresses are available. Public registrations have customer access. |
| 04.03 | Owned orders and documents | Local | Signed-in customers can see their orders, invoices and credit documents. Authorization tests restrict access by customer. |
| 04.04 | Guest recovery and account maintenance | Partial | A guest can claim a paid order with a matching verified account and a single-use receipt code within 30 days. Email changes and full data export remain open. |
| 04.05 | Account and contact mismatch | Partial | The checkout contact address can differ from the signed-in account. Make the recipient clear and define how staff verify corrections. |

### 05 · Cart & checkout

[server.py](../server.py) · [public/shop.js](../public/shop.js) · [checks/market_checks.py](../checks/market_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 05.01 | Browse, filter and cart controls | Local | Search, category, availability and price sorting work. Shoppers can adjust cart quantities and remove items. |
| 05.02 | Review and server pricing | Local | Review uses server prices, discounts, tax and shipping. Submission rechecks the quote and guards against a repeated request. |
| 05.03 | Continuity and mixed shipments | Partial | Carts rely on browser storage. Check restricted storage and interrupted checkout. There is no account cart sync or split delivery for one basket. |
| 05.04 | Approval before commitment | Partial | Approval is checked at quote and submission. A listing can still be visible before it is eligible. Show this status in Products and at the point of selection. |
| 05.05 | Stripe amount boundaries | Verify | The code validates totals from 50 to 99,999,999 cents. Later confirm the actual account and currency limits with the provider. |
| 05.06 | Maximum line count | Local | Local checkout construction consolidates a request over 100 lines. Detailed items stay on the store order. Provider acceptance is deferred. |

### 06 · Payment gateway integration

[store/payments.py](../store/payments.py) · [server.py](../server.py) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 06.01 | Stripe environment and account | Setup | Account onboarding, credentials, signing secret and real SKU approvals are outstanding. Leave the external connection off for now. |
| 06.02 | Hosted card checkout and events | Verify | Hosted checkout and event handling exist. Use an authorized test account later to verify redirects, signatures, duplicates and delayed events. |
| 06.03 | Timeout, retry and abandoned holds | Partial | Retrying with the original key and reviewing an expired session are supported. Rehearse timeouts and cross-device attempts and confirm stock after late events. |
| 06.04 | Stripe refunds and comparison | Partial | Refund requests, idempotent retries and charge comparisons exist. Verify real provider events, fees and refunds started outside the shop. |
| 06.05 | Disputes and settlement operations | Partial | Dispute events can hold release. Evidence submission, deadlines and payout matching are still external. |
| 06.06 | Additional gateways and payment options | Missing | Additional gateways and payment methods have no dedicated integration. Only select these if needed. |
| 06.07 | Late refund failure and correcting entries | Partial | A late failure creates a reversal exception and preserves the credit owed. Staff still need to resolve the exception and verify the customer received the money. |
| 06.08 | Payment risk review before release | Partial | Review and dispute events can halt dispatch and automated fulfillment. Rehearse reviewer handoff and release using actual provider events later. |

### 07 · Amazon MCF & FBA inventory

[mcf/service.py](../mcf/service.py) · [mcf/config.py](../mcf/config.py) · [checks/mcf_checks.py](../checks/mcf_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 07.01 | New live product eligibility | Partial | Ordinary item IDs and variants can be approved for eligible products. A strict separate category and identity check still applies to Amazon. Verify each real listing if used. |
| 07.02 | Amazon seller authorization | Setup | Seller authorization, production permissions and approved inventory mappings remain external. Skip this area for a self-fulfilled store. |
| 07.03 | FBA availability sync | Verify | Inventory sync checks identity, availability and staleness locally. Verify with the seller account before relying on live counts. |
| 07.04 | MCF estimate and order creation | Verify | Quote and submission paths were exercised with simulated responses. Real fees, delivery estimates and orders remain unverified. |
| 07.05 | Packages, cancellation and retry | Verify | Local tests cover packages, cancellation rejection, retry and reconciliation. Run a controlled account exercise before enabling this method. |
| 07.06 | Amazon reverse logistics and fee import | Missing | Amazon return labels, intake, reimbursements and fee settlement import are absent. Arrange a separate process if using this channel. |
| 07.07 | Closed short shipment resolution | Partial | Closed short shipments can receive capped partial or full credits without creating local stock. Reshipment and returns still require separate handling. |

### 08 · Shipping & fulfillment

[store/parcels.py](../store/parcels.py) · [server.py](../server.py) · [checks/commerce.spec.mjs](../checks/commerce.spec.mjs)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 08.01 | Manual parcel timeline | Local | Staff can create and track a manual parcel shipment with carrier, number, status and notes. Verify the buyer’s tracking experience. |
| 08.02 | Local assignments and delivery proof | Local | Local delivery supports driver assignment, status and proof. Set up actual service areas before offering local delivery. |
| 08.03 | Carrier rates, labels and tracking feeds | Missing | No integrated carrier rates, purchased labels, collection bookings or live scans. The existing manual shipment flow can be used for a small shop. |
| 08.04 | Multiple parcel shipments and backorders | Missing | Multiple separate parcels and backorders for a single self-fulfilled order are missing. Define how to handle partial availability. |
| 08.05 | Ship-by promises and delay consent | Missing | No per-order ship-by promise, overdue queue or recorded agreement to a revised date. Assign someone to review delays and record customer decisions. |
| 08.06 | Approval changes during fulfillment | Local | Revoked approval blocks dispatch while cancellation stays available. Confirm how staff handle the order balance after cancelling. |
| 08.07 | Lost, damaged and returned-to-sender parcels | Partial | Exceptions and notes exist. Carrier claims, evidence, linked replacements and returned-to-sender intake are missing. |

### 09 · Employee management & permissions

[store/team.py](../store/team.py) · [public/operations.js](../public/operations.js) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 09.01 | Bootstrap accounts | Setup | The configured primary administrator has full dashboard access and other admins cannot demote or deactivate it. Supply private live staff details separately. |
| 09.02 | Invitations and employee status | Local | Invitations, activation, role updates, suspension and session revocation work. Restrict administrator invitations to trusted staff. |
| 09.03 | Tasks and activity | Local | Assignments, completions and recent activity are visible. Driver access is limited to assigned work. |
| 09.04 | Granular permissions and dual control | Missing | Roles are broad. There are no separate catalog, support, finance and publishing permissions or independent approvals. |
| 09.05 | Business continuity when the owner is absent | Missing | No formal deputy or coverage workflow. Assign a backup operator and verify access to critical services. |

### 10 · Orders, returns & refunds

[store/payments.py](../store/payments.py) · [store/parcels.py](../store/parcels.py) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 10.01 | Order handling | Local | Staff can search orders, review the timeline, prepare paid orders and manage delivery, returns and documents. |
| 10.02 | Return request | Partial | A buyer can request a return after delivery. Item-level requests, eligibility windows, approval, receipt, exchange and a return authorization number are missing. |
| 10.03 | Local refund calculations and stock | Local | Local calculations handle partial quantities, discounts, tax and prior restocks. Verify the shop’s expected totals on actual product and shipping examples. |
| 10.04 | Cancellation and order corrections | Partial | Certain shipments can be cancelled and orders refunded. No general self-service cancellation, item substitution or address correction flow. |
| 10.05 | Guest status, returns and invoice access | Partial | Guest tracking and return requests work. A verified account can claim a guest order for invoice access. Lost-email and expired-code exceptions need a support procedure. |
| 10.06 | Mixed-condition returns | Local | A damaged item excluded from a partial restock stays excluded after a balance refund and bulk restock. The cost remains recorded. No warehouse quarantine bins. |
| 10.07 | Paid but cancelled exception | Partial | Staff can see a paid cancellation exception. A named owner must decide between refund and replacement and document completion. |

### 11 · Automated transactional email

[store/mail.py](../store/mail.py) · [mcf/service.py](../mcf/service.py) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 11.01 | Transport, retries and message status | Setup | A queue, retries, transport and status screen exist. Connect an actual sender and confirm delivery to a controlled inbox. Local demo mail stays local. |
| 11.02 | Core templates and triggers | Local | Staff can edit core email templates. Account links, order updates, receipts, cancellation, returns and refunds have triggers. The Amazon shipment subject follows the published store name. |
| 11.03 | Guest confirmation and service emails | Verify | A paid guest receipt includes a private link and claim code. A return request triggers an update. Check sender identity, content and arrival in a real inbox. |
| 11.04 | Delivery feedback | Missing | No automatic bounce, complaint or delivery feedback feed. Monitor the mailbox and suppress failed addresses until integrated. |
| 11.05 | Delivery instructions for the guest | Local | A guest can return to the store through the private link on the paid receipt. Keep that receipt accessible and test the service procedure for lost messages. |

### 12 · Sales tax & invoicing

[store/tax.py](../store/tax.py) · [store/market.py](../store/market.py) · [checks/market_checks.py](../checks/market_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 12.01 | Configured sales tax | Local | Configured rates and rules are applied to quotes. Confirm actual rates and covered destinations separately. |
| 12.02 | Nexus, address jurisdiction and exemptions | Missing | No automatic location-based obligation, fine-grained address jurisdiction or exemption management. Document the intended selling area and have the configuration reviewed. |
| 12.03 | Invoice and credit note generation | Local | Invoice and credit PDFs are generated from order data. Verify seller details, tax and sample totals. |
| 12.04 | Tax close and evidence | Partial | Reports and CSV support review. Define close dates, adjustment evidence, reconciliation and filing procedures outside the shop. |
| 12.05 | Marketplace versus direct sales records | Missing | No separate marketplace facilitator and warehouse footprint records. Keep direct sales and third-party channel evidence separately where applicable. |

### 13 · Financial reporting & profitability

[store/finance.py](../store/finance.py) · [checks/store_checks.py](../checks/store_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 13.01 | Sales, tax and CSV | Local | Sales, tax, date filters and CSV exports exist. Confirm date boundaries and sample totals. |
| 13.02 | Goods costs and inventory valuation | Partial | Cost snapshots and valuation estimates exist. Missing costs affect profit reporting. Verify counts and decide how to treat freight, write-offs and returns. |
| 13.03 | Actual margin | Partial | Estimated margin depends on cost records and entered fees. Actual processing costs, freight, platform charges and overheads need reconciliation. |
| 13.04 | Bookkeeping and settlement close | Missing | No general ledger integration, journal export or deposit matching. Reconcile order exports to external statements. |
| 13.05 | Availability versus inventory value | Partial | A hold reduces availability. Distinguish reserved, physically held, damaged and in-transit goods when valuing stock. |
| 13.06 | Historical sales by SKU | Partial | SKU changes are now blocked after sale. Verify older data before grouping historical sales by variant. A past identity change can affect reported SKU totals. |
| 13.07 | Liquidity and reserve planning | Missing | No cash forecast or reserve planning. Maintain this outside the shop if needed. |

### 14 · Marketing, discounts & SEO

[store/marketing.py](../store/marketing.py) · [public/operations.js](../public/operations.js) · [checks/cms_checks.py](../checks/cms_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 14.01 | Percentage coupons | Local | Percentage discounts exist. Check the final order total, eligibility and refund treatment. |
| 14.02 | Promotion rules | Missing | No advanced discount engine for combined offers, quantity breaks, gift-with-purchase or timed product markdowns. |
| 14.03 | Subscription consent | Local | Signup confirmation, withdrawal and consent records exist. Test the actual subscription and unsubscribe emails. |
| 14.04 | Commercial campaigns | Partial | Outbound campaigns require a sender and postal address outside demo mode. Check the final footer, opt-out behavior and delivery before enabling promotions. |
| 14.05 | Search metadata and index quality | Partial | The dashboard can set or remove custom search titles and descriptions. Canonical metadata, sitemap and product markup exist. Review unavailable products, stock markup and indexing. |
| 14.06 | Analytics and customer lifecycle | Missing | No integrated funnel analysis, customer segments or automated lifecycle journeys. Decide what measurements are useful before adding tracking. |
| 14.07 | Policy and offer evidence at sale | Missing | No order-level archive of the exact terms, offer and delivery promise displayed at purchase. Preserve that evidence if needed. |

### 15 · Security & customer privacy

[auth.py](../auth.py) · [server.py](../server.py) · [checks/security_checks.py](../checks/security_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 15.01 | Session and browser protections | Local | Session and browser protections have local regression coverage. Recheck under the actual hostname and serving configuration. |
| 15.02 | Credential storage and recovery | Partial | Password hashes, recovery and session revocation exist. Plan a versioned credential upgrade path and verify recovery before staff onboarding. |
| 15.03 | Staff MFA and sensitive approvals | Missing | No built-in staff multi-factor authentication or independent sensitive-action approval. Arrange protected staff access and review recovery. |
| 15.04 | Rate limits behind a proxy | Partial | Application limits exist. Test how a real proxy identifies customers, handles bursts and alerts operators. |
| 15.05 | Privacy, retention and deletion | Partial | Profile deletion and consent revocation exist. Some records remain for orders and support. Define retention, export, deletion, backup expiry and restoration procedures. |
| 15.06 | Tracking and audit trail | Partial | Audit and tracking records exist. Review link lifetime, lost-link handling, privileged events and access to production logs. |
| 15.07 | Audience and children's privacy decision | Setup | Confirm the intended audience, data being collected, advertising choices and any review needed before accepting real customer data. |
| 15.08 | Incident response and vendor control | Setup | Identify vendors, escalation contacts and incident decisions. Rehearse a provider outage and a privacy incident before opening. |

### 16 · Database reliability & recovery

[store/ops.py](../store/ops.py) · [checks/security_checks.py](../checks/security_checks.py)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 16.01 | Storage and migrations | Local | The SQLite store tracks mode, migrations and schema compatibility. Keep persistent storage separate from application files. |
| 16.02 | Backup job and restore commands | Verify | Local backup and restore commands work. Prove the target storage permissions, failure alerts, copy integrity and recovery time with a realistic dataset. |
| 16.03 | Safe recovery and provider replay | Partial | Recovery revokes access, pauses outstanding fulfillment work, cancels releases and suppresses pending communications. Reconcile changes with all providers before resuming. |
| 16.04 | Offsite protection and recovery targets | Setup | Establish protected offsite copies, retention and an acceptable recovery time. Restore an independent copy and verify it. |
| 16.05 | High availability | Missing | No automatic failover or highly available database. Decide based on actual availability needs and measured usage. |
| 16.06 | Slow payment service and database writers | Partial | Some provider waits can delay database writes. Measure concurrency with slow responses and separate long-running work where necessary. |

### 17 · Infrastructure & deployment

[checks/build.py](../checks/build.py) · [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 17.01 | Release packaging | Local | Packaging builds an allowlisted archive and smoke-tests the extracted application in fresh demo and non-demo databases. |
| 17.02 | Serving and worker isolation | Partial | The local application serves traffic and runs background jobs together. A supervised production host, web entry point, isolation and restart procedure need verification. |
| 17.03 | Domain and runtime settings | Setup | Provision the final domain, encrypted web connection, persistent data, private configuration and a restricted staging environment. |
| 17.04 | Observability and launch gates | Partial | Health endpoints, structured logs and exception counts exist. Configure alerts for unavailable workers, queues, storage, backups and failed customer journeys. |
| 17.05 | Infrastructure and controlled releases | Missing | No complete controlled staging promotion, infrastructure provisioning and rollback workflow. Rehearse a repeatable release. |
| 17.06 | Ownership of critical services | Setup | Assign an owner and backup contact for code, domain, hosting, email, billing and provider recovery. |

### 18 · Automated testing

[playwright.config.mjs](../playwright.config.mjs) · [checks/market_checks.py](../checks/market_checks.py) · [checks/commerce.spec.mjs](../checks/commerce.spec.mjs)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 18.01 | Backend suites | Local | Local backend suites exercise storefront, accounts, publishing, fulfillment, store operations and market behavior using isolated data. |
| 18.02 | Browser and accessibility suites | Local | Browser tests cover Chromium, Firefox and WebKit storefront layouts and accessibility examples. Admin journeys use Chromium. Real-device testing remains separate. |
| 18.03 | Types, syntax, package and provider models | Local | Syntax, style, typing, packaging and provider model checks exist. Repeat these after changes to the release candidate. |
| 18.04 | Production-shaped acceptance | Verify | Local simulations cannot prove a final-domain sale, mailbox delivery, live dispatch or full restore. Rehearse the intended production process separately. |
| 18.05 | Business exception coverage | Partial | Regression cases cover mixed returns, schedule conflicts, historic SKUs, provider limits, approval changes and exception paths. Extend the matrix with actual business data and authorized services. |

### 19 · Admin dashboard usability

[public/admin.js](../public/admin.js) · [public/operations.js](../public/operations.js) · [checks/commerce.spec.mjs](../checks/commerce.spec.mjs)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 19.01 | Routine admin controls | Local | Overview links directly to branding, homepage, navigation, templates, policies and products. A customer signup never grants store management. |
| 19.02 | Workload indicators and data volume | Partial | Workload counts and payment exception views exist. Lists largely load in full and some exceptions need manual follow-up. |
| 19.03 | Guided commercial setup | Partial | Setup shortcuts provide a starting point. A guided checklist with a responsible person, status and corrective action for each blocker is missing. |
| 19.04 | Order-list scale | Partial | Orders can be searched and filtered. Test expected volumes and add server-side pagination, saved views and bulk actions as needed. |

### 20 · Customer service & other functionality

[server.py](../server.py) · [public/app.js](../public/app.js) · [public/admin.js](../public/admin.js)

| ID | Capability | Status | Finding and next step |
| --- | --- | --- | --- |
| 20.01 | Store locations | Local | Staff can edit locations, addresses, hours and map information. Check the actual customer-facing locations before linking them. |
| 20.02 | Support desk | Partial | Inquiries have a reference, acknowledgment and basic status. Threaded replies, assignment, attachments and escalation are missing. |
| 20.03 | Warranty, registration, affiliate, workshop and dealer programs | Partial | The shared forms collect requests. They do not run warranty claims, bookings, commissions, dealer access or registrations. Hide services you will not offer. |
| 20.04 | Additional retail features | Missing | No gift-card ledger, wishlists, subscriptions, verified reviews, wholesale prices or marketplace feed management. These are optional retail choices. |
| 20.05 | Product evidence and safety complaints | Missing | No complete per-product supplier evidence file, incident triage or affected-buyer workflow. Keep product-specific records and assign responsibility for urgent complaints. |
| 20.06 | Warranty terms before purchase | Partial | Warranty information can be published as a page. Per-product links, version history at purchase and decisions on claims need a defined process. |

## Storefront and product details

| ID | Task | Status | Finding and next step |
| --- | --- | --- | --- |
| S01 | Change the logo, favicon, colors, type and spacing | Local | Edit the published name, suffix, logo, favicon, palette, typography and spacing in Branding. Choose from built-in fonts. |
| S02 | Move, duplicate or hide homepage sections | Local | Arrange sections and blocks, duplicate content and check visibility on mobile and desktop. |
| S03 | Use different desktop and mobile hero images | Local | Banner controls include desktop and mobile images, positioning, zoom and overlays. |
| S04 | Create promotional pages, FAQs and policies | Local | Use Pages for drafts, links, policy text and redirects. Approve the final content before publication. |
| S05 | Build menus and announcements | Local | Edit header links, footer groups, announcements and mobile navigation. |
| S06 | Keep a media library | Local | Search uploaded assets and record sources, rights, usage and alternative text. Product photos have a separate workflow. |
| S07 | Save, preview, publish and roll back a design | Local | Preview a saved version and use the confirmation flow. Older versions remain available. |
| S08 | Recover an unsaved edit | Local | Undo, redo and recovery work in the editor. Save a shared version before changing sessions. |
| S09 | Design custom layouts for each product or collection | Partial | Individual products can have a custom layout. Category views share a collection template. |
| S10 | Change checkout, tracking and account pages | Partial | Checkout and account pages allow surrounding sections, layout and labels. Tracking, required fields and provider steps have limits. |
| S11 | Schedule a campaign or save sections for reuse across pages | Local | Schedule page or site publication and reuse linked sections. This covers site content. Marketing email scheduling is separate. |
| S12 | Run a rotating image slideshow | Local | Use the image slideshow and set the interval and block images. |
| S13 | Send visitors to a video page | Local | Link an image or button to an HTTPS video page. |
| S14 | Play a hero video on the homepage | Local | The homepage can play an uploaded hero video with poster, mobile fallback, pause and reduced motion support. |
| S15 | Upload an MP4 or WebM | Partial | Compatible H.264 MP4 is supported. WebM and automatic transcoding are unavailable. |
| S16 | Embed YouTube or Vimeo inside a page | Local | Supported YouTube and Vimeo URLs open on request. Test actual permissions and playback for the selected video. |
| S17 | Add a product demonstration video to the gallery | Missing | Product galleries are photo-only. A video section on a product template can show a demonstration outside the gallery. |
| S18 | Add, edit, archive and restore products | Local | Use Products to create, edit, archive and restore listings. Archiving keeps existing order details. |
| S19 | Add product photos | Local | Upload a cover and additional labeled images in Gallery. Keep permissions for the actual product photos. |
| S20 | Set SKU, variant price and stock | Local | Variants support separate identifiers, prices and stock. Create a new variant when a sold SKU needs to change. |
| S21 | Accept payment for a newly listed SKU | Setup | Non-demo SKUs need independent approval. External provider tests remain deferred. |
| S22 | See whether every product is ready to sell | Missing | There is no combined per-product review of stock, cost, rights, approval, delivery and tax. Check each item separately. |
| S23 | Prepare one product privately and schedule its launch | Missing | New product listings can be public immediately. Scheduled page publication does not schedule product availability. |
| S24 | Create new categories and curated collections | Partial | Type a category when editing a product. Multiple curated memberships, manual ranking and automation remain open. |
| S25 | Sell several colors and sizes | Partial | A variant can represent an option combination. Independent size and colour selectors with a generated matrix are missing. |
| S26 | Show specifications and compare products | Partial | A description and feature field exist. Structured specifications and a configurable side-by-side comparison are limited. |
| S27 | Duplicate products or bulk-edit a catalog | Missing | No duplication, spreadsheet import or bulk change flow for listings. |
| S28 | Display regular and sale prices | Partial | Change the unit price and issue percentage codes. Separate compare-at prices and timed markdowns are missing. |
| S29 | Manage bundles or kits | Missing | A single listing can describe a set. Component stock and linked kit fulfillment are missing. |
| S30 | Control image ordering and reuse | Partial | Cover replacement and labeled gallery uploads exist. Gallery sorting and shared product assets remain limited. |
| S31 | Search, sort and filter the store | Local | Search by text, filter category and availability, and sort by price on the collection page. |
| S32 | Filter by attributes or price range | Missing | Attribute facets and selectable price bands are missing. |
| S33 | Promote related items | Partial | Featured sections can promote selected items on a custom product layout. Automated recommendations are missing. |
| S34 | Manage search visibility and URLs | Partial | Set and clear metadata overrides in Marketing. Check missing-product URLs and structured availability. |
| S35 | Collect verified product reviews | Missing | No verified review intake, moderation or rating display. |
| S36 | Let customers request restock alerts | Missing | Staff see low-stock counts. Shoppers cannot subscribe to availability notices by SKU. |
| S37 | Offer wishlists or saved carts across devices | Missing | Cart contents live in one browser. Account-based lists and synchronized shopping carts are missing. |
| S38 | Measure the shopping funnel | Missing | Sales reports exist. Product-view, add-to-cart and checkout conversion analysis is missing. |
| S39 | Recover abandoned checkouts | Partial | The browser can remember cart items. There is no managed recovery campaign, cross-device restore or reminder sequence. |
