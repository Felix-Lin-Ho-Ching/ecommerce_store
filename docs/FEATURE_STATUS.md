# FOAMFIELD feature status

Reviewed on 10 December 2026 for `dev/frontend-maintenance`. Verification refers to the isolated loopback demo and the checks described in the [demo acceptance report](DEMO_ACCEPTANCE_REPORT.md).

## Completed and verified in the demo

| Feature | Verified behavior |
| --- | --- |
| Storefront and public navigation | The homepage, collections, product pages, guide and footer dialogs, tracking entry, and public admin sign-in render across Chromium, Firefox and WebKit at three sizes. HTTP checks cover eight served routes and 22 bundled assets. |
| Catalog, search, comparison, gift guide and gallery | The browser checks cover seeded product links, search and category controls, comparison and gallery images. The demo upgrades known legacy image references, preserves uploaded images and advertises packaging assets that can be served. |
| Cart navigation and keyboard focus | Adding an item and removing the last item work in the browser. Focus moves to Keep shopping after removal. The catalog and current-page cart work with browser storage writes blocked. |
| Authentication and read-only tracking | Local invitation-gated customer enrollment, sign-in, session expiry, role boundaries and private tracking responses are covered by defensive checks. The tracking form supports old and current links and offers a retry for an unknown code. |
| Informational intake and store locator | Support, product registration, workshops, host, dealer, affiliate and warranty forms accept synthetic submissions. Protected staff views control access. Newsletter intake stores an address locally. Store search and directions URL construction are covered with fixtures. |
| Demo privacy and recovery | Scheduled and startup cleanup apply the configured support and newsletter cutoffs. Tests verify exact cutoffs, retry, rollback, mode isolation, log redaction and recovery with snapshot sessions and invitations invalidated. |
| Dispatcher media controls | Defensive checks verify authorization, image normalization, archived database photo access and the allowlist for bundled assets. |

## Implemented with verification or broader workflow still open

| Feature | Repository capability and remaining evidence |
| --- | --- |
| Staff catalog editor, variants, stock and discount screens | Source includes listing edits, inventory at one stock location, stock history and mock discount codes. The full authenticated administration flows still need end-to-end coverage. |
| Checkout quote and simulated orders | Server-side pricing, eligibility, simulated payment outcomes and stock reservation are implemented. This acceptance review covers public navigation and read-only fixtures. Transactional checkout coverage is open. |
| Dispatcher queues, local delivery, parcels, returns and refunds | Source includes manual dispatch, parcel tracking, return intake, demo refunds and restocking. End-to-end transactional verification, carrier labels, external fulfillment and repair or replacement logistics remain open. |
| Reporting, customer directory and audit | Staff views include transaction totals, CSV export, customer accounts and recorded actions. Report accuracy and export workflows still need end-to-end verification. Export storage and audit retention require operator controls. |
| Workshops, partner inquiries and newsletters | Intake is verified in the demo. Booking, attendance, partner accounts, commissions, mailing-list delivery and withdrawal workflows remain open. |
| Employee management | Dispatcher and driver roles and delivery assignment exist. Comprehensive onboarding, offboarding, permission management, credential administration and scheduling are missing. |
| Public customer registration | Local invitation-gated enrollment is verified. Public registration still needs mailbox verification, abuse controls and an approved self-service process. |
| Payment integration verification | Stripe checkout, webhook and refund handlers exist in source. A merchant-approved test account, HTTPS webhook and end-to-end evidence for checkout, refunds, receipts and reconciliation are outstanding. |

## Missing commercial capabilities and external dependencies

| Requirement | Status and dependency |
| --- | --- |
| Amazon Multi-Channel Fulfilment (MCF) | Missing. Order and SKU mapping, submission, tracking, cancellations, error handling and reconciliation depend on an eligible Amazon account, provider approval and an approved test setup. |
| Automated email notifications | Missing. A mail provider, verified sender and approved event, consent and retention design are needed. |
| External provider eligibility and approval | Unverified. The selected providers must confirm merchant and fulfillment eligibility, account approval, operating terms and permissions. |
| Image reuse and commercial publication | Unverified. Manufacturer-source credit is recorded. Rights for the bundled product and packaging images and provenance for the illustrative assets require operator evidence. |
| Hosting-level data protection and recovery | Unverified. Hosting and backup operators must verify encryption, key access, filesystem permissions, proxy and log handling and snapshot expiry. |

The production privacy gaps also include tracking-token revocation, broader retention and deletion, and reconciliation of changes after a snapshot. [Data privacy review](DATA_PRIVACY_REVIEW.md) · [Security review](SECURITY_REVIEW.md)
