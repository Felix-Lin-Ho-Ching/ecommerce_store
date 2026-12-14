# FOAMFIELD Amazon Multi-Channel Fulfilment

**Default state** — Disabled, empty approvals, no Amazon traffic, no shipment email. None of the bundled listings qualifies. A merchant must independently verify each physical product, seller account and listing. Only ordinary puzzles, building sets, plush toys and board games are supported. Restricted goods are ineligible.

This integration supports a single merchant. US stores use domestic US addresses, USD and Amazon Standard. Add an Amazon Standard delivery zone under **US market**. Australian stores retain domestic AU addresses and AUD. All cart lines must qualify together. The app retains its existing parcel and local delivery workflows. It never silently changes a paid order to another method.

## Run an isolated mock

Use Python 3.12 with [the runtime dependency](requirements.txt) installed. From the repository root run the following command.

```sh
python -m checks.mcf_demo --us
```

1. Open [the local MCF dashboard](http://127.0.0.1:4318/admin?section=mcf) and sign in with the [demo dispatcher](README.md#walk-through-a-fresh-demo). This helper starts a temporary database with a fictional Sky puzzle and a matching mock permit. It ignores production settings.
2. Choose **Enable** and wait for the inventory check. Expect verified stock of 25. In a separate browser session, sign in under Account with `buyer@fixture.test` and `fictional-buyer`, then add the puzzle from the collection and use a fictional US address in Boston, MA 02108 with a `.test` email.
3. Choose **Amazon Standard**, review the fee of USD 7.50 and simulate payment. Return to the dispatcher dashboard to follow the order. Mock status advances on a poll every 15 seconds or on **Reconcile**. Try cancellation before dispatch on a separate order. Stop the helper with Ctrl+C.
4. For the normal storefront run `python server.py`. This path has no test permit. Mock and sandbox modes require a demo database. Leave `MCF_MODE=disabled` for normal operation without Amazon.

## Register and authorise an Amazon application

1. The primary account holder should register a developer profile in the [Solution Provider Portal](https://solutionproviderportal.amazon.com/). Confirm seller participation, MCF availability, inventory ownership and the applicable marketplace with Amazon. Register a private seller application for the merchant’s own account using [Amazon’s registration instructions](https://developer-docs.amazon.com/sp-api/docs/registering-your-application).
2. Request the [Amazon Fulfillment role](https://developer-docs.amazon.com/sp-api/docs/roles-in-the-selling-partner-api). Verify access to both [Fulfillment Outbound](https://developer-docs.amazon.com/sp-api/docs/fulfillment-outbound-api) and [FBA Inventory summaries](https://developer-docs.amazon.com/sp-api/reference/getinventorysummaries). An operator flag records approval only. Amazon still enforces the permissions.
3. Use [self-authorisation for private applications](https://developer-docs.amazon.com/sp-api/docs/authorizing-selling-partner-api-applications) to authorise the intended seller. Reauthorise after role changes. Obtain the Login with Amazon client ID, client secret and seller refresh token. Independently match the account and authorisation before recording its seller ID. The configured ID partitions local jobs and cannot attest which account owns a token.
4. Inject settings from a secret manager into the server process. Keep credentials, approval files and live databases outside the repository and web root. Revoke compromised tokens, rotate the secrets and restart the process. [Connecting to SP-API](https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api) describes the LWA exchange. This client caches access tokens only in memory, refreshes early, retries one authentication rejection and refuses redirects.

## Settings and environments

[.env.example](.env.example) lists settings without secrets. The Python process reads the environment directly. It does not load a dotenv file. Use a different private `DATABASE_PATH` and approvals file for every environment. Shut down old server processes before changing the configuration.

| Setting | Configuration |
| --- | --- |
| `MCF_MODE` | `disabled` (default) skips the worker, outbound client, approvals and Amazon checkout. `mock` is offline and demo-only. `sandbox` requires `DEMO_MODE=1` and synthetic data. `production` requires `DEMO_MODE=0` and all production checks below. |
| `MCF_REGION`, `MCF_MARKETPLACE_ID` | Use `na` and `ATVPDKIKX0DER` for US stores. Use `fe` and `A39IBJ37TRP1C6` for Australia. Other combinations fail startup. See [endpoints](https://developer-docs.amazon.com/sp-api/docs/sp-api-endpoints) and [marketplace IDs](https://developer-docs.amazon.com/sp-api/docs/marketplace-ids). |
| `MCF_SELLER_ID`, `MCF_SERVICE_ID` | Seller ID required for both connected modes. Leave the optional service identifier empty unless Amazon provides one for the Outbound service header. |
| `MCF_LWA_CLIENT_ID`, `MCF_LWA_CLIENT_SECRET`, `MCF_LWA_REFRESH_TOKEN` | Required for sandbox and production. The token exchange uses `api.amazon.com`. API hosts are fixed by mode and region. |
| `MCF_TIMEOUT_SECONDS` | Network timeout between 1 and 30 seconds, default 10. |
| `MCF_APPROVALS_FILE` | Private, read-only UTF-8 JSON file. No path means no approved variants. A malformed list or duplicate SKU fails startup. |
| `MCF_PRODUCTION_ENABLED`, `MCF_FULFILLMENT_ROLE_APPROVED` | Leave both at 0 until production approval. Both must equal 1 in production. |
| `MCF_VERIFIED_GRANT_SHA256` | Production only. Store the fingerprint from the verified private seller grant separately from the credentials. Changes to the seller, market, client ID or refresh token require fresh verification. |
| `MCF_EMAIL_ENABLED`, `MCF_SMTP_HOST`, `MCF_SMTP_USER`, `MCF_SMTP_PASSWORD`, `MCF_SMTP_FROM` | Shipment email defaults off. Enabling it requires production, a verified sender and complete TLS SMTP settings on port 465. |

## Verify the seller grant

For a private application, the merchant must check the seller ID in Seller Central and obtain the refresh token while signed into that seller account. Before activating production, compute this confirmation value once in the trusted environment holding the verified grant. The command reads the settings already injected into that environment and prints only the digest.

```sh
python -c "import os; from mcf.config import digest; print(digest([os.environ['MCF_'+k] for k in ('SELLER_ID','MARKETPLACE_ID','LWA_CLIENT_ID','LWA_REFRESH_TOKEN')]))"
```

Save the result privately as `MCF_VERIFIED_GRANT_SHA256`. Keep that value independent of the running server. Computing it automatically on startup would defeat the check. On each new access token and at most five minutes between checks during use, the client also requires active, unsuspended participation in the configured marketplace through the [Sellers API](https://developer-docs.amazon/sp-api/docs/sellers-api). That operation confirms marketplace access. The account-to-token association relies on the merchant's independent verification.

## Approve and verify a SKU

1. Create an ordinary toy listing in the catalog editor using an approved photo and the correct category. Add each variant and verify its local SKU. Existing seeded products cannot be remapped. In **Admin → Amazon MCF → Review identity**, copy the variant ID and SHA-256 fingerprint.
2. An independent operator should check the actual item, approved use, seller SKU, ASIN, new condition and exact FBA product title. Record the review outside the app. The listing and seller title must identify the approved category. Automated text checks are an additional veto and cannot establish the physical identity of goods.
3. Write an array of reviewed entries in the following format. This fictional example has a deliberately unusable fingerprint.

```json
[
  {
    "variant": "toy-11111111111111111111",
    "category": "Puzzles",
    "fingerprint": "0000000000000000000000000000000000000000000000000000000000000000",
    "sellerSku": "PUZZLE-SKY-48",
    "asin": "B000000001",
    "title": "Sky puzzle"
  }
]
```

Use exact categories `Puzzles`, `Building Sets`, `Plush Toys` or `Board Games`. One unique seller SKU per variant is supported, using up to 40 letters, digits, dots, underscores or hyphens. An ASIN has ten uppercase letters or digits. No browser endpoint can supply a replacement SKU or issue an arbitrary Amazon order.

4. Set the file path, restart and choose **Enable** for each reviewed mapping. Choose **Sync inventory** and **Refresh**. Confirm the last check, verified quantity and seller identity. Expect checkout only for available items verified in the past 15 minutes. Selecting **Disable** removes the mapping immediately for subsequent checks. Review edits to identity fields, including the main image, and repeat the approval process. Changes to price or stock alone preserve the identity.
5. Verify that the seller SKU corresponds to the Outbound `productIdentifier.amazonSku` in the authorised account. Inventory sync checks seller SKU, exact ASIN, product title, condition and fulfillable count. Unknown or mismatched identities fail closed. Mapping approval is isolated by mode, seller, marketplace and service.

## Contract and sandbox testing

[The Outbound v2026-07-04 reference](https://developer-docs.amazon.com/sp-api/reference/fulfillment-outbound-v2026-07-04) and [FBA Inventory v1](https://developer-docs.amazon.com/sp-api/docs/fba-inventory-api) define the operations used here.

| Operation | HTTP request | Success cases checked |
| --- | --- | --- |
| `getMarketplaceParticipations` | `GET /sellers/v1/marketplaceParticipations` | Production check for active participation and matching currency for US or AU |
| `getInventorySummaries` | `GET /fba/inventory/v1/summaries` | 200 with details, marketplace and seller SKUs |
| `getOrderPreview` | `POST /fulfillment/outbound/2026-07-04/previews` | 200 with quantities, delivery interval and estimated fee |
| `createOrder` | `POST /fulfillment/outbound/2026-07-04/orders` | 200 order or 202 processing |
| `getOrder` | `GET /fulfillment/outbound/2026-07-04/orders/{orderId}?shipments=INCLUDE` | 200 with package and tracking details |
| `cancelOrder` | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/cancel` | 202 request accepted, followed by status checks |

Run the [development checks](README.md#development-checks) and the following commands with the Python environment active. The schema check uses `jsonschema` as a test-only dependency. It downloads three public [pinned Amazon models](https://github.com/amzn/selling-partner-api-models/tree/d2f82d9afd02b18f3ba8ac9c4773b06a3475eb01/models) and checks their SHA-256 digests. To run offline with those files, pass their directory to `python -m checks.mcf_models`.

```sh
npm run check:mcf
npm run check:security
npm run check
python -m pip install jsonschema
python -m checks.mcf_models
npm run build
```

Local examples and mock tests provide no evidence of Amazon account authorisation or service availability. For a separate authorised test follow the [SP-API sandbox guide](https://developer-docs.amazon.com/sp-api/docs/sp-api-sandbox) and [dynamic Outbound guide](https://developer-docs.amazon.com/sp-api/docs/fulfillment-outbound-dynamic-sandbox-guide).

1. Start a clean, private demo database with `MCF_MODE=sandbox`, `DEMO_MODE=1`, connected settings and both production flags off. Verify the dashboard mode, region and marketplace. Use only invented customer details and a `.test` address. Sandbox mode sends these fields externally.
2. Have the authorised tester provision a synthetic ordinary toy via the sandbox inventory operations `createInventoryItem` and `addInventory`. Check the returned identity and availability before approving it. If the account or sandbox lacks a matching AU product or AUD offer, record the blocked case and leave checkout disabled.
3. Review the quote, approve the simulated payment and match one storefront order to one Amazon reference. Use the sandbox-only `updateOrderStatus` and `updatePackage` tools outside the store to exercise split shipments, delivery and a shortfall. Test cancellation separately before shipment. The runtime never creates inventory or simulates transitions on Amazon.
4. Record redacted evidence of permission failures, stale data, retries, cancellations, package visibility and fees. Never switch to production to resolve a sandbox test failure.

## Production activation and operations

**Activation can create real shipments.** Require merchant approval, successful authorised testing, an eligible catalogue, image clearance and commercial, privacy, security and recovery sign-off. See the [open requirements](docs/FEATURE_STATUS.md). No production activation is part of local verification.

1. Provision a private live database, protected HTTPS origin, supervised single server process and [verified Stripe setup](README.md#stripe-connection). Set distinct staff credentials, `PUBLIC_URL`, live Stripe key and webhook signing secret. Confirm payment, cancellation, refund and settlement controls separately.
2. With Amazon checkout unavailable, prepare the approved listings and live permits. Confirm role approval, account identity, authorised inventory, fee policy, shipping service and customer disclosures. For an approved launch set `DEMO_MODE=0`, `MCF_MODE=production` and both production flags to 1. Restart and enable only reviewed mappings. A failed startup or missing verification should block release.
3. The app charges the summed Standard estimate in the store currency, in cents. The estimate is single-use, tied to the reviewed address and items, and expires after ten minutes. The app validates inventory and delivery again at checkout and before submission. The existing free delivery threshold applies to local and parcel shipping only. A verified live Stripe event must match the stored session, amount, currency and payment intent requirements. Amazon inventory remains separate from local stock. A preview does not reserve Amazon stock.
4. Monitor **Amazon MCF** for the last inventory result, failures and recent events. Inventory refreshes every ten minutes with enabled mappings. Order polling runs every five minutes while active. A paid order uses its store ID as the permanent Amazon reference. The worker sends `SHIP` with `FILL_OR_KILL` and tracks each returned shipment, line, package and final shortfall. Reconcile any undelivered units and financial adjustments manually.
5. Only the linked customer and authorised dispatcher see carrier and package numbers. Guests see a status summary via the private order link. Optional email sends a generic status to the checkout address. No address, tracking token or package number appears in its body. Disabled email produces no outbound job. Delivery uses a stable message ID and may repeat after an ambiguous SMTP failure. Verify sender configuration, suppression, recipient handling and monitoring before enablement.

## Troubleshooting and recovery

| Symptom | Action |
| --- | --- |
| `no_mappings`, `identity_mismatch`, `ineligible` | Review mode, listing fingerprint, active variants, enabled permits and the exact FBA identity. Sync inventory after correcting the cause. |
| `permission`, `unauthorized`, `authentication`, `merchant_inactive` | Check the authorised seller, region, credentials, grant, service ID and roles. Reauthorise when required. Never log raw responses or headers. |
| `stock`, `unavailable`, `fee_changed`, `address` | Hold the order. Recheck the address, quantities, Standard service and price. Resolve changes with the customer. Cancel before submission if needed. |
| `rate_limit`, `network`, `provider_failure` | The client limits calls per operation. Jobs use exponential backoff with jitter and honour numeric Retry-After. Transient jobs pause after eight failed attempts. Inventory continues periodic retries. Review the cause before selecting **Reconcile**. |
| `sending`, `unconfirmed`, `manual_review` | Verify the original reference directly in Amazon. A lost response triggers lookups before any retry. After three missing lookups and another absence the worker may resubmit once using the same reference. Further absences stop submission. **Reconcile** may submit eligible queued work. Never create a replacement order for an uncertain reference. |
| Cancellation requested or rejected | A queued order can close locally. For a remote order, wait for confirmed status. A rejection keeps polling active. Cancellation issues no refund. Use existing refund controls only when eligible and reconcile shortfalls separately. |
| `mail_failure` | Check the SMTP TLS certificate, port, credentials, sender and delivery records. Review provider acceptance before manual intervention. |

[The migration](mcf/schema.sql) runs on server startup. It adds mappings, orders, jobs, hashed checkout keys, a log, notification events, mock records and a due-time index. It leaves pre-existing orders unenrolled. Each job has a unique key and five-minute lease. Use one supervised worker per database for predictable provider limits.

Back up the closed database privately before upgrading. Include the queue in recovery planning. Disable mappings to stop new purchases while reconciling open shipments. Before rollback, suspend writes, stop workers and reconcile paid orders with Stripe and Amazon. Preserve references, job state, refunds and mail receipts. An older backup can contain stale payment and submission states. Never replay a restored queue without reconciling later events. The demo recovery tool is for synthetic snapshots only. See [backup controls](docs/DATA_PRIVACY_REVIEW.md#sqlite-and-backup-controls).

`npm run build` creates and smoke-tests `dist/foamfield.zip`. Install Python and the pinned runtime dependency separately on the target. The ZIP contains the original demonstration assets, whose commercial publication rights remain open. Keep it private.
