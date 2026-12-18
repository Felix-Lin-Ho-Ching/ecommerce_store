# US store pre-release report

19 December 2026 · Private testing only

**Launch is on hold.** The review covers the 61 tasks in the original Pre-release checklist.xlsx. Rows below use the workbook’s row numbers. The workbook describes an older revision. This report covers the changes on `dev/frontend-maintenance`.

| Result | Tasks | Meaning |
| --- | ---: | --- |
| Local | 22 | The software requirement is present and checked locally. This includes existing features. |
| Partial | 18 | The store implements part of the requirement. Setup, verification or a further integration is open. |
| External | 20 | Needs business evidence, a third party, physical hardware, deployment or an owner decision. |
| N/A | 1 | The workbook marked this outside scope. |

**21 of the workbook’s 29 launch blockers remain open** under this assessment. Five are partially addressed and 16 need outside action. The other eight passed local software checks, including the existing US market support. Provider verification is tracked separately.

## What changed

The storefront gained clearer product pages, a more useful cart, a shorter mobile checkout and explicit policy acceptance. The server rechecks product restrictions, destination and age requirements. Payment tests exercise one-time tokens and failures. The release also adds an encrypted backup path, a login limit at the proxy and authenticated monitoring. Fast cart navigation and overlapping editor saves were fixed during regression testing.

Row 67 records a follow-up change outside the 61 workbook tasks. Flagged variants default to disabled outside demo mode. The owner switch applies across the store. There is no legal determination, identity check, live special-handling service or confirmed payment approval. The local store uses fictional data. No provider application, transaction, payout, deployment or merge was performed.

## Verification

The original checks below ran on 18 December. The follow-up results for row 67 are recorded separately at the end of this report.

- All 149 Python tests passed. The complete Playwright run passed 86 of 87 cases. One US checkout case timed out while editing a zone before the prior settings had finished refreshing. The test now waits for the saved review to appear. All 13 commerce and editor cases passed together on the subsequent run, including that case. Across the runs, all 87 distinct browser cases passed.
- [US market tests](../checks/market_checks.py) and [gateway tests](../checks/release_checks.py) passed all 22 checks. They use synthetic goods and simulated responses.
- The [load and recovery exercise](../checks/rehearse.py) completed 80 loopback requests with six workers and a 47 ms 95th percentile. Restoring and checking a small encrypted fixture took 31 ms including corruption rejection. Both copies were on this computer. Production recovery time is unknown.
- A local HTTPS rehearsal covered Caddy, Waitress, protected routes and throttling. The test used temporary credentials. The private keys did not appear in the public catalog. The build extracted and smoke-tested an 80-file runtime package. Static checks, Python typing and dependency audits passed.
- The refreshed [local demo](http://127.0.0.1:4331/) served all eight fictional items after a verified backup and migration to schema 17.

## Release sequence

1. Resolve the business, asset, product, jurisdiction, tax and fulfillment reviews. Keep unapproved items on hold.
2. Enter verified seller details, policies, rates and approved ordinary test data on a private staging deployment. Provision secrets through the host, outside chat and source control.
3. Repeat payment, mail, alert, recovery and device checks on staging. Resolve any remaining gateway authentication requirements. Review the result before merging.
4. Record processor approval, controlled live verification and an owner decision separately. Passing automated tests alone does not authorize launch.

See the [manual test plan](MANUAL_TESTING.md), [US store guide](US_MARKET.md), [deployment guide](DEPLOYMENT.md#us-payment-gateways) and [operations guide](OPERATIONS.md).

## Business and approvals

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 6 | Blocker | US entity and EIN | External | Business records need owner confirmation. |
| 7 | Blocker | Bank acceptance | External | Written acceptance of the business and its product list remains outstanding. |
| 8 | Blocker | Merchant account | External | No approval for the actual catalog was supplied. |
| 9 | Blocker | Gateway account | External | No merchant account linkage was verified. |
| 10 | Blocker | State and city review | External | The store has no certified legal rule set. Qualified counsel must review each product and destination. |
| 11 | Blocker | Asset rights | External | The [asset register](ASSET_LICENSING_REGISTER.md) still holds all 13 legacy images. Supply authorized brand assets and permission records. |
| 12 | Required | Liability insurance | External | The admin can record a coverage date. No policy was purchased or verified. |
| 13 | Required | Tax registrations | External | Sales reports support review. Registration and nexus determinations require the business and its adviser. |
| 14 | Required | California assessment | External | Obtain a product-specific assessment and any required warning text. |
| 15 | — | FFL | N/A | Marked N/A in the source workbook. No independent licensing determination was made. |

## Payments

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 16 | Blocker | Hosted payment entry | Local | Added Authorize.Net AcceptUI with a single-use token, tested with a simulated form. The store does not need card numbers or security codes. |
| 17 | Blocker | Payment lifecycle | Local | Added signed event verification, replay checks, transaction lookup, review holds, voids, partial and full credits, and reconciliation. Ambiguous requests stay pending. |
| 18 | Required | Stripe restrictions | Local | The reviewed SKU allowlist and per-variant checks remain in effect. The owner switch applies across gateways. It does not grant processor approval. |
| 19 | Required | AVS, CVV and 3D Secure | Partial | Address or security-code mismatches hold local orders. Stripe requests 3D Secure. Authorize.Net challenges and external rejection rules remain unverified. A local hold does not reverse a charge. |
| 20 | Required | Card form usability | Partial | Added card marks, address autofill hints and 16px checkout inputs. Provider-hosted fields still need device and autofill checks. |
| 21 | Required | Disputes and statement name | Partial | Added case tracking, deadlines, notes and dispatch holds. Confirm the statement descriptor and response process with the processor. |
| 22 | Blocker | Gateway sandbox | Partial | Simulated approval, decline, bad address, uncertain response, void and refund paths passed. These need a repeat against the actual provider sandbox. |

## Checkout safeguards

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 23 | Blocker | SKU restrictions | Local | Added separate restricted, hazardous and signature flags. An unreviewed or changed listing cannot proceed through non-demo checkout. |
| 24 | Blocker | State and city blocks | Local | Server checks at quote, purchase and release cover state, ZIP and city. The postal lookup can block a whole ZIP and cannot establish municipal boundaries. Approved rules are still needed under row 10. |
| 25 | Blocker | Age confirmation | Local | Checks the highest applicable minimum across cart items and the state. Saves the attested threshold and review with the order. This is a customer statement only. |
| 26 | Required | Adult signature | Partial | The delivery zone must offer adult signature service. The customer must confirm 21+. Signature collection is handled by the carrier. |
| 27 | Required | Buyer acknowledgement | Local | An explicit checkbox covers terms and local responsibility. The order records the policy revision and stale checkouts require a new review. |
| 28 | Required | Product warnings | Local | The California flag requires warning text. Product and checkout display the supplied warning for every destination. Row 14 remains open. |

## Fulfillment, tax and US settings

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 29 | Blocker | Fulfillment decision | External | No inventory operator, stock allocation or third-party facility was selected. |
| 30 | Blocker | Carrier approval | External | No approved special-handling carrier contract was supplied. |
| 31 | Blocker | Product safety records | External | No verified product documentation or packaging review was supplied. |
| 32 | Blocker | Ground-only eligibility | Partial | Parcel checkout requires a matching ground service for hazardous items. Carrier arrangements and tracking are manual. |
| 33 | Required | Shipping rates | Partial | The admin supports state and ZIP zones, fees and free shipping thresholds. Real fees and coverage remain unset. |
| 34 | Required | Labels and tracking | Partial | Automatic label purchases are refused for orders containing a flagged variant. Manual tracking remains available. Real carrier credentials, label and tracking checks remain open. |
| 35 | Required | Checkout sales tax | Local | Existing destination rules, delivery tax, rounding, invoices and credits were exercised. A combined rate cannot model every street or exemption. |
| 36 | Required | Approved tax coverage | Partial | State and ZIP rates can be entered. Missing production coverage blocks checkout. Real rates and applicability need validation. |
| 37 | Required | Invoice seller details | Partial | Checkout snapshots the business profile. Enter and verify the actual issuer. |
| 38 | Blocker | US market | Local | New US databases use USD, US state and ZIP validation and domestic zones. Existing AU databases retain their currency and history. |

## Catalog and customer experience

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 39 | Blocker | Actual inventory | External | An eight-item fictional homeware demo is available. Production SKUs, USD prices, unit costs and stock were not supplied. |
| 40 | Blocker | Merchant media and specifications | External | The gallery accepts photos and MP4 videos together. Actual authorized media, specifications and reviewed documents are outstanding. |
| 41 | Required | Brand and icon | Partial | The editor supports branding and the favicon route responds. The final business identity still needs approval. |
| 42 | Blocker | Policies | Partial | US draft templates, publication checks and checkout acknowledgement are present. Replace placeholders, review actual practices and publish approved policies. |
| 43 | Required | Public business contacts | Partial | The admin can publish a business address, email and phone in the footer. Real contact details are missing. |
| 44 | Blocker | Separate production from demo | Local | Non-demo startup uses a neutral catalog and separate credentials. Sample artwork, credits and demo notices stay out of the public production storefront. Demo pages retain clear labels. |
| 45 | Required | Product pages | Local | Added prominent pricing, a quantity selector, hidden redundant options, purchasing information and detail sections. Verified reviews remain available. |
| 46 | Required | Cart | Local | Added photos, line totals, removal, low-stock notices and free-delivery progress when applicable. Navigation waits for in-flight cart changes. |
| 47 | Required | Checkout layout | Local | Streamlined header, no site menu or footer, grouped fields, item photos and prices that stay on one line. |
| 48 | Required | Private navigation | Local | Public footer omits admin and staff links. Server-side permissions still apply. |
| 49 | Polish | Mobile menu | Local | Compact navigation is available on small screens. |
| 50 | Polish | Text weight | Local | Aligned menu and footer link and button typography. |
| 51 | Polish | Cart count | Local | Centered count badge retained across layouts. |
| 52 | Required | Search and sharing | Local | Metadata, canonical links and structured product data are in place. Set the final origin and recheck indexing after deployment. |

## Hosting and operations

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 53 | Blocker | Host and HTTPS | Partial | Local Caddy and Waitress rehearsal passed. The production domain, DNS, host, certificate and PUBLIC_URL are outstanding. |
| 54 | Blocker | Managed secrets | Partial | Added a credential-file loader and a [systemd example](../deploy/store-credentials.conf.example). No production secrets were provisioned. |
| 55 | Required | Mail delivery | Partial | Local outbox, retries, order, receipt and shipment checks passed. Sender DNS, SPF, DKIM, DMARC and actual inbox delivery are unverified. |
| 56 | Required | Backups and recovery | Partial | Added authenticated encryption, read-back verification and a timed local recovery test. A separately managed off-host destination, retention and real recovery drill are still needed. |
| 57 | Required | Alerts | Partial | Added token-scoped metrics to the independent probe. It detected a simulated backup failure. Schedule it elsewhere and verify alert delivery and recovery. |
| 58 | Required | Proxy limit and load | Local | Caddy login throttling and a local concurrency rehearsal passed. Production traffic capacity is unknown. |
| 59 | Required | Accounts and roles | Local | Existing customer accounts, staff permissions, session clearing and login limits were tested. |

## Release and acceptance

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 60 | Blocker | Merge to main | External | Work is on `dev/frontend-maintenance`. The merge to `main` is deferred pending staging acceptance. |
| 61 | Blocker | Staging with sandbox | External | No external staging host or provider credentials were supplied. |
| 62 | Blocker | Local end-to-end checks | Local | Synthetic browser journeys and API tests cover destination and age rejection, simulated service restrictions, tax, a sale and return, credits and email queue records. Rows 22 and 55 cover provider validation. |
| 63 | Required | Real phones | External | Automated mobile viewports do not establish results on physical iPhone and Android hardware. |
| 64 | Blocker | Processor review | External | The site was not submitted. Approval remains outstanding. |
| 65 | Blocker | Live payment and payout | External | No funds moved. A live payment, refund, payout and bank reconciliation remain outstanding. |
| 66 | Blocker | Owner sign-off | External | The release decision belongs to the owner after all applicable gates pass. |

## Follow-up change

| Row | Priority | Task | Result | Evidence or outstanding work |
| ---: | --- | --- | --- | --- |
| 67 | Required | Owner switch | Local | Reviewed flagged products are sellable by store parcel when `SPECIAL_SALES_AUTHORIZED=1`. The switch defaults to off. Local and Amazon delivery remain excluded. Shippo label purchase is refused for the whole order, including mixed carts. Use manual tracking. |

On 19 December, all 154 Python tests and all 87 Playwright tests passed locally. The tests cover the default-off setting, parcel eligibility, destination checks at quote and release, age and service requirements, manual tracking, refusal of label purchases and unchanged unflagged routes. A mixed-cart test confirmed that local delivery reappears after the flagged item is removed. The tests used synthetic orders and simulated providers. No production setting was changed.
