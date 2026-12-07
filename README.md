# Foam Field

An independent Nerf toy storefront built with Python 3.12, SQLite and browser JavaScript. The catalog uses sample AUD pricing and Hasbro product photos. The hero image is illustrative. Local delivery is configured for six sample Sydney postcodes.

## Preview

Install dependencies with `python -m pip install -r requirements.txt`, then run `python server.py` from this directory. The default port is 3000. The preview runs in demo mode with a simulated payment and a separate database under `work/`. Use fictional contact and delivery details.

1. Add a toy to the cart and choose local employee delivery with postcode `2000`.
2. Try a declined payment, then approve it and keep the private tracking link. You can also cancel and return to your saved cart. No payment credentials are required.
3. In the staff portal, use `dispatch@foamfield.test` / `demo-dispatch` and assign the order.
4. In a separate browser session, use `driver@foamfield.test` / `demo-driver`. Mark it out for delivery, then record a delivery note or a failed attempt.
5. The tracking link shows payment, fulfillment history and proof of delivery. A delivered order can submit a return request. Dispatch can issue a full refund.

For parcel orders, staff record the carrier and tracking number, then mark the parcel delivered. The application includes manual dispatch and carrier tracking entry.

## Catalog editor

Sign in to the staff portal as the dispatcher and select **Manage products**. Add a Nerf toy or gear listing, upload or replace its JPG, PNG or WebP photo, edit its price and details, and remove or restore it. Photos and listings are saved in SQLite. Removing a listing hides it from the shop and prevents a new checkout for it. Existing orders retain their original product names and prices.

## Stripe connection

Set `DEMO_MODE=0` with Stripe test credentials first. Use the deployment's HTTPS base URL for `PUBLIC_URL`. Set `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `DRIVER_EMAIL`, and `DRIVER_PASSWORD` through the deployment secret store. Optionally configure additional drivers with `DRIVER_ACCOUNTS_JSON` (an object mapping employee emails to passwords), eligible postcodes with `LOCAL_POSTCODES` (comma-separated), and a persistent SQLite location with `DATABASE_PATH`. Keep the demo database separate from deployment data.

Register `POST /api/stripe/webhook` for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.expired`, `refund.created`, and `refund.updated`. The server prices cart items, verifies webhook signatures and payment totals, and stores Stripe transaction and refund references. Stripe hosts card entry and receives the customer's receipt email. Confirm receipt delivery, production tax treatment, fulfillment rates and launch catalog details using the merchant's settings.

The Cloud preview is private to the environment owner. Use a public HTTPS deployment for a merchant webhook. The hosted Stripe flow needs merchant credentials and end-to-end testing with a Stripe test checkout before launch. There is no live carrier API, inventory feed or mailing-list service connection. Newsletter, support and registration submissions are stored locally.

## Reference feature audit

The main navigation, footer, collections and linked public pages on [TASER.com](https://taser.com/) informed this feature list. Foam Field adapts the storefront to Nerf toys with its own design and content.

| Public feature | Foam Field |
| --- | --- |
| Catalog, accessories, search, product details and comparison | Catalog categories, product views, text search and comparison. Staff manage listings, prices and photos. |
| Featured promotions and gift guide | Gift guide sorted by price and free shipping at the configured order threshold. Staff can create percentage codes for mock checkout. |
| Sign-in, cart and checkout | Customer accounts and order history, cart, and mock approval, decline, retry and cancellation. Stripe integration is optional and requires merchant configuration. |
| Shipping policies and eligibility | Parcel fees, postcode eligibility, free-shipping threshold and employee dispatch. Staff enter parcel tracking manually. |
| Return, repair and replacement support | Return requests, full and partial demo refunds, SKU-level restocking and a warranty inquiry that staff can review. No automatic replacement guarantee or repair logistics. |
| Product registration and product resources | Registration intake, manufacturer manual search, FAQ and play guides. |
| Content hub, company pages and newsletter | Play and shopping guides, company and preview privacy information, and saved newsletter sign-ups. No publishing CMS, press feed or email provider. |
| Training and trainer resources | Workshop requests and host applications. No booking calendar or attendance system. |
| Find a store | Staff-managed store directory with postcode and suburb search, opening hours and directions. Starts empty until staff publish locations. |
| Dealer, affiliate and restricted external purchasing programmes | Staff-reviewed retail and affiliate inquiries. Partner accounts, commission tracking and external purchase programmes are outside this preview. |
| Weapon-specific eligibility and services | Foam Field sells Nerf toys and uses postcode delivery eligibility and toy support workflows. |

The audit covers public navigation and features. The reference site's private checkout configuration, partner systems and internal operations are not available for inspection.

## Store admin

Open `/admin` and use the demo dispatcher account. Products contains the catalog and photo editor, and Variants lets you manage sellable options by SKU. Inventory includes available units, low-stock filtering and recorded adjustments. The original products start with 25 sample units per SKU. New products and variants start at zero unless you enter stock.

Orders and Local delivery provide searchable queues and order detail. Orders snapshot their item prices and SKUs, so later catalog edits do not rewrite order records. A mock approval deducts inventory in the same transaction as payment confirmation. Declined or cancelled mock checkout attempts never deduct inventory. A delivered demo order with an open return request supports quantity-based partial refunds, with optional restocking after inspection. Full refunds have a separate restock action.

Discounts creates percentage codes for mock checkout. Overview reports order totals net of refunds and exports transaction and fulfillment status to CSV. Inventory is tracked at a single stock location. Live carrier labels, mail automation and merchant settlement remain external integrations.

## Shopping pages and admin links

The storefront links to `/collections`, `/products/<id>`, `/cart`, `/checkout`, `/confirmation` and `/tracking`. Confirmation and tracking use a private order token. Checkout validates an Australian postcode, shows eligible delivery methods and obtains a server-calculated quote. The server compares the quote with current prices, stock and discounts before creating the order. Demo approval and stock changes are transactional.

The admin includes Customers and Reports, plus order detail URLs that require an admin session. Product galleries support verified catalog packaging photos and additional uploaded images. The Reports section includes stock and catalog related staff activity in the audit history and an order CSV export. Preview payments and refunds remain simulated. Live payments, automated email and live carrier services require separate merchant integrations.
