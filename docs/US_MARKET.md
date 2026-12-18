# US store setup

A new database defaults to the United States and USD. Existing stores with an Australian catalog or order history remain in AUD. Each database has a persistent market marker. A conflicting `STORE_MARKET` stops startup. There is no automatic currency conversion.

## Preview in Windows Command Prompt

From the repository root, with the Python environment active, run

```cmd
python -m pip install -r requirements.txt
set STORE_MARKET=US
set DEMO_MODE=1
set DATABASE_PATH=work\us-demo.sqlite3
set MCF_MODE=disabled
python server.py
```

Open [US market](http://localhost:3000/admin?section=market) and sign in with the demo dispatcher from the [README](../README.md#walk-through-a-fresh-demo). Use fictional data. A new demo has a sample seller, sample domestic shipping prices and a zero-tax fallback. New production stores have no seller profile, delivery zones or tax rules configured. Keep the databases and provider settings separate. Use the [deployment guide](DEPLOYMENT.md) for staging and production.

## Configure the store

1. In **US market**, enter the legal business name, contact email, phone, street, city, state and ZIP. Enable public contact details only after reviewing the business address and phone. Set the reporting time zone. The order stores the seller details at checkout so later edits leave invoices and credits intact. Website branding and policy text remain in Storefront Editor.
2. In **Products** and **Variants**, verify USD prices for each SKU. Under **Financials**, record unit costs in cents. To move an Australian business to a US store, preserve the original database and configure the new catalog, branding and USD prices in a separate database.
3. Under **US market → Domestic shipping**, add zones for parcel, local or Amazon Standard delivery. Enter two-letter state codes separated by commas, or ALL for the 50 states and DC. Leave both ZIP limits blank for statewide coverage. More specific inclusive ZIP ranges take priority. Ranges for a given method and state cannot overlap. A ZIP+4 uses its first five digits for pricing. The address check uses the offline zipcodes package for state matching. It does not verify individual street addresses or the final four digits.
4. Set parcel and local fees in dollars. Free shipping starts at the specified item subtotal before discounts. Leave the threshold blank to always charge the fee. Amazon Standard uses the verified estimate. It also requires [MCF setup](../AMAZON_MCF_SETUP.md), approved mappings and available inventory. Ineligible methods cannot be selected at checkout.
5. In **Tax & invoices**, enter an approved combined percentage for each destination. Choose whether to tax delivery. A ZIP range overrides its state default. Enter zero explicitly for a reviewed zero-rate destination. Production checkout blocks uncovered addresses. Changing the business profile, zones or tax rules invalidates earlier quotes.
6. Review an order and check the item subtotal, discounts, delivery, tax and final USD total. The server uses integer cents and rounds tax half up separately for discounted goods and taxable freight. Tax rates accept four decimal places. Tax is added to prices. Refunds issue credits against the original invoice.
7. **Financials** and the monthly **Tax & invoices** summary use store-local calendar boundaries. The CSV identifies the reporting time zone and currency. Underlying event timestamps, invoice issue stamps and audit logs retain UTC. Changing the time zone can regroup historical activity across calendar boundaries.

## Product reviews and launch controls

1. Open **US market → Product restrictions** as an administrator. The payment allowlist and the admin review are separate. Non-demo checkout requires both. Each review covers one active variant and its current SKU, option label, name, description and feature. Changes to these fields require a new review. A copied listing starts without approval. Recheck reviews before changing an item or processing paid orders.
2. Leave anything unverified on hold. For flagged variants use the [store parcel settings](#store-parcel-settings) below. Standard goods may use merchant stock or, where separately supported, approved Amazon inventory. Third-party warehouse integration is outside this release.
3. Exclude states and five-digit ZIPs. Enter cities one per line using a two-letter state and city name. The server checks the typed city and the associated postal names. It blocks a whole ZIP when a listed city is associated with that ZIP. A postal name cannot establish municipal limits. Block the broader area or keep the item on hold whenever the boundary is uncertain. The application contains no verified legal rules database.
4. Enter the age threshold for any item that requires a customer statement. A state-specific minimum can raise the threshold. With a zero default and no applicable minimum the prompt is hidden. Mixed carts require the highest threshold. Adult-signature delivery has a minimum of 21. The order records the confirmed threshold and review version. It collects no DOB or ID. The California warning flag requires supplied text. Supply reviewed product-specific warning text where required. Warnings appear on the detail page and in checkout for every destination. Confirm wording, placement, formatting and any labeling obligations independently before making an item available.
5. In **Pages**, create shipping, returns, privacy and terms pages. Replace every bracketed instruction in the suggested US text. Verify business practices, approve the final text and publish the pages. Published policies appear in the public footer. Checkout requires an explicit terms and local-law acknowledgement, saved with the policy revision. An older checkout must be reviewed again after policies change. Administrators use `/admin` and dispatchers or drivers can bookmark `/#staff`.
6. Use **Tax & invoices → Sales by destination state** to review invoices and credits by year. The figures use this store's documents only, include delivery and exclude tax from sales and credit amounts. Review other channels, physical locations and inventory with a tax adviser. Complete any required registrations with the authorities. See the [Streamlined Sales Tax remote seller guidance](https://www.streamlinedsalestax.org/for-businesses/remote-seller-faqs).
7. Open **Launch & tasks → Service settings**. After independent confirmation, record the policy review, coverage end date for product liability insurance, tax review and provider approvals. Live US checkout checks these declarations and four published policies. The coverage date is inclusive through that UTC day. Tax edits clear the tax confirmation. Business or shipping zone edits clear tax and provider confirmations. These are merchant declarations. The store cannot bind insurance, file registrations or confirm outside approvals.

Keep live credentials disabled until all other checks are complete. Test checkout can exercise the flow before live declarations. A demo accepts unreviewed fictional listings but still enforces any explicit blocks. Shipping and tax defaults in a demo are examples.

## Store parcel settings

1. Open **US market → Product restrictions**, expand the exact SKU and select **Store parcel (flagged products)** under **Fulfillment decision**. This route requires at least one of the restricted, hazardous or adult-signature flags.
2. Save the applicable flags, destination exclusions, minimum ages and warning text. Under **Domestic shipping**, create or edit a **Parcel** zone for the destination. Select the required service options. ZIP-specific zones take precedence over statewide coverage.
3. The owner setting `SPECIAL_SALES_AUTHORIZED=1` enables reviewed flagged variants on the special, store and either routes outside demo mode. Set it in the server environment and restart the application. It applies across the store. The default is off. Turning it off also holds outstanding flagged shipments.
4. Local delivery and Amazon MCF remain excluded for flagged variants. A Shippo token does not determine eligibility. Enter the carrier and tracking number in **Shipments → Dispatch**. A signature, permit or identity check requires external verification.

## Scope and verification

The tax rules support a single combined rate per destination for uniformly taxable goods. ZIP boundaries can differ from taxing jurisdictions. The store does not determine nexus, resolve street-level taxes, manage product exemptions or file returns. Use this configuration only where the merchant has verified that the rule fits the transaction. See the [New York tax department's jurisdiction guidance](https://www.tax.ny.gov/pubs_and_bulls/tg_bulletins/st/sales_tax_rates_additional_sales_taxes_and_fees.htm).

For a repeatable demo, set a parcel override of $3.25 for MA 02108 and a fictional 8.875% rate with exempt delivery. A $24.95 item should show $2.21 in sales tax and $30.41 total. These are test values. Run `python -m unittest checks.market_checks` and `npx playwright test --project=commerce` to exercise the local flows. Stripe, Authorize.Net and Amazon responses are simulated. Run `python -m unittest checks.release_checks` to verify payment holds, refunds, signed notifications, consent and simulated service restrictions. No merchant accounts, credentials or real payments are required for these checks.
