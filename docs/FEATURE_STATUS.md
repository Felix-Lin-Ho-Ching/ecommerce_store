# FOAMFIELD feature status

Reviewed on 10 December 2026 on `dev/frontend-maintenance`. Status reflects the repository and the isolated demonstration environment. The [frontend QA report](frontend-qa.md), [security review](SECURITY_REVIEW.md) and [data privacy review](DATA_PRIVACY_REVIEW.md) describe the checks and their scope.

**Implemented** means the stated capability exists in the app. **Partially implemented** means a demo, manual or source-level portion exists and the broader requirement is open. **Missing** marks an absent capability. **Unverified** means completion depends on evidence that is still outstanding.

## Storefront and operations

| Requirement | Status | Evidence and remaining scope |
| --- | --- | --- |
| Storefront, collections, product pages, gallery, search, comparison and gift guide | Implemented | The local storefront renders the seeded catalog. Automated checks cover navigation, catalog controls, gallery, keyboard use, responsive layouts and selected accessibility rules across Chromium, Firefox and WebKit. |
| Staff catalog, media, variants, SKU inventory and discounts | Implemented | Dispatcher screens and API handlers cover listing edits and archival, image normalization, variants and stock changes at a single stock location. Percentage discounts are available in mock checkout. The defensive checks cover image upload, authorization and archive privacy. |
| Shopping cart, checkout quote and simulated order/payment lifecycle | Implemented | The app includes cart persistence, server-side pricing and eligibility, mock approval, decline and cancellation, and stock reservation. Current regression coverage includes public pages and read-only order fixtures. End-to-end transaction verification remains open. |
| Dispatcher queues, local delivery and parcel fulfillment | Partially implemented | Source includes dispatcher queues, driver assignment and delivery-state changes. Manual parcel tracking is available. Carrier labels, live carrier integration and external fulfillment are open. |
| Returns, refunds, restocking and warranty support | Partially implemented | The app supports return requests, demo refunds and restocking, and warranty intake. Automated replacement or repair logistics and a verified live refund flow are open. |
| Customer sign-in, order history and tracking | Implemented | Existing accounts can sign in. Account-linked orders and authorized staff have role-specific views. Public bearer links show limited order details. Defensive tests verify ownership boundaries and credential expiry. |
| Reporting, customer directory and staff audit | Implemented | The dispatcher portal provides order totals, CSV exports, customer emails and recorded staff actions. Export storage and approved audit retention remain operational dependencies. |
| Product resources, informational pages and store locator | Implemented | Manuals link to the manufacturer. Guide, FAQ, delivery and company content and the staff-managed store directory are present. Browser checks cover navigation and the locator’s rendering of inert text. |
| Support, product registration, workshops, partner and warranty forms | Partially implemented | The app stores inquiries locally and gives dispatchers a status workflow. Workshops and partners have intake forms. Booking, attendance, partner accounts and commissions are open. |
| Newsletter intake | Implemented | The app stores signup addresses locally and returns a generic acknowledgement. The demo requires a `.test` address and applies retention. Mailing-list delivery and withdrawal workflows are open. |
| Demo enrollment and database privacy | Implemented | Local invitations are single-use. The app separates demo and live databases, prunes expired credentials, and enforces configurable support and newsletter retention. A rehearsed restore clears snapshot credentials and reapplies the retention cutoff. |
| Hosting-level data protection and recovery | Unverified | Hosting encryption, key access, deployed filesystem permissions, proxy logs and snapshot lifecycle require operator evidence. Local ACL and isolated recovery checks are recorded in the privacy review. |

## Outstanding commercial requirements

| Requirement | Status | Remaining work or dependency |
| --- | --- | --- |
| Amazon Multi-Channel Fulfilment (MCF) | Missing | Define and implement order and SKU mapping, submission, tracking, cancellations, error handling and reconciliation. Requires an eligible Amazon account, provider access and approved test configuration. |
| Comprehensive employee management | Partially implemented | Dispatcher and driver roles and assignment provide a starting point. Employee onboarding and offboarding, permission management, credential administration and scheduling remain open. |
| Automated email notifications | Missing | Requires a mail provider, verified sender, delivery configuration and a reviewed event, consent and retention design. The local newsletter and inquiry stores provide intake only. |
| Public customer registration | Partially implemented | Local invitation-gated demo enrollment works. Live public signup is disabled. Mailbox verification, abuse controls and a reviewed self-service flow are outstanding. |
| Payment integration verification | Unverified | Stripe checkout, webhook and refund handlers are present in source. Merchant-approved test credentials, an HTTPS webhook and end-to-end evidence for checkout, refunds, receipts and reconciliation are outstanding. |
| External provider eligibility and approval | Unverified | Merchant and fulfillment eligibility, account approval, operating terms and permissions require current confirmation from the selected providers. |
