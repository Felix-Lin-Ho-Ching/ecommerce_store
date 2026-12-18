# Store feature report

18 December 2026 · US storefront · Ready for private testing

| Area | What you can do |
| --- | --- |
| Shopping and checkout | Search, filter, compare options, see available prices, keep a cart across tabs or signed-in devices, and review delivery, discounts and tax before a simulated payment. |
| US product reviews | Hold individual variants, restrict fulfillment sources, exclude states, cities and ZIPs, collect age statements and display approved warnings. The server checks the cart and rechecks dispatch. |
| Payments | Review a total, pay through a hosted provider for approved ordinary goods, reconcile, void or refund and track disputes. Local tests use simulated providers. |
| US reporting | Check rate coverage against shipping zones. Review billed sales, credits, invoice counts and net tax by destination state and calendar year. |
| Product galleries | Upload photos and MP4 videos together, choose the main photo and drag items into order. Shoppers can swipe, play a video, view photos full screen and zoom in. |
| Store management | Set the name, branding, pages and menus. Preview changes, manage photos, import or duplicate products, schedule releases, record image rights and follow the launch checklist. |
| Orders and support | Prepare orders in bulk, scan items, print packing slips, split parcels and track delivery. Handle eligible address changes, cancellations, returns, exchanges, warranty claims and support conversations. |
| Staff and operations | Assign limited staff access, configure authenticator codes, review activity, monitor background jobs, back up the database and run recovery checks. |
| Customer engagement | Save products, request restock alerts, moderate verified reviews, offer discounts and promotional credit, and send campaigns to confirmed subscribers. |
| Inventory and reporting | Manage suppliers, purchase orders, lots, warehouse transfers, kits and preorders. Review sales, costs, expenses and deposits. Export invoices, financial reports and journal entries. |

## Where to start

Open **Admin → Launch & tasks** for outstanding setup and daily work. **Overview → Edit store name** opens the editor. The [walkthrough](MANUAL_TESTING.md) includes a sample sale and a return.

## Before accepting orders

Use the [US launch guide](US_MARKET.md#product-reviews-and-launch-controls) to configure product rules. The owner switch allows reviewed flagged products by store parcel with manual tracking. Ground and adult-signature options are checked against the selected zone. The store does not verify ID or permits. The service uses Waitress behind Caddy. Local verification covers a temporary HTTPS certificate, a synthetic mail queue, simulated payment and carrier responses and a database recovery drill.

- Supply your own catalog, stock, image permissions, business details, shipping rules, tax settings and policies. Run a complete test order with your intended setup.
- Gateway verification, merchant approval and banking remain outstanding. Deposits are entered manually. Accounting uses CSV exports. Gift vouchers grant promotional discounts and cannot be purchased for cash.
- Test the actual email inbox, carrier account, staff authenticators and hosting environment. Rehearse alerts and offsite recovery there. The [operator guide](OPERATIONS.md) covers the settings. Local tests used fictional data and simulated providers.

The [original audit](ECOMMERCE_AUDIT.md) is a historical checklist. Its missing-feature counts predate this implementation.
