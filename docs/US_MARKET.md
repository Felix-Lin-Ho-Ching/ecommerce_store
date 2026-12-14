# US store setup

A new database defaults to the United States and USD. Existing stores with an Australian catalog or order history remain in AUD. Each database has a persistent market marker. A conflicting `STORE_MARKET` stops startup. There is no automatic currency conversion.

## Preview in Windows Command Prompt

From the repository root on the Module 2 branch, with the Python environment active, run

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

1. In **US market**, enter the legal business name, contact email, street, city, state and ZIP. Set the reporting time zone. The order stores the seller details at checkout so later edits leave invoices and credits intact. Website branding and policy text remain in Storefront Editor.
2. In **Products** and **Variants**, verify USD prices for each SKU. Under **Financials**, record unit costs in cents. To move an Australian business to a US store, preserve the original database and configure the new catalog, branding and USD prices in a separate database.
3. Under **US market → Domestic shipping**, add zones for parcel, local or Amazon Standard delivery. Enter two-letter state codes separated by commas, or ALL for the 50 states and DC. Leave both ZIP limits blank for statewide coverage. More specific inclusive ZIP ranges take priority. Ranges for a given method and state cannot overlap. A ZIP+4 uses its first five digits for pricing. The address check uses the offline zipcodes package for state matching. It does not verify individual street addresses or the final four digits.
4. Set parcel and local fees in dollars. Free shipping starts at the specified item subtotal before discounts. Leave the threshold blank to always charge the fee. Amazon Standard uses the verified estimate. It also requires [MCF setup](../AMAZON_MCF_SETUP.md), approved mappings and available inventory. Ineligible methods cannot be selected at checkout.
5. In **Tax & invoices**, enter an approved combined percentage for each destination. Choose whether to tax delivery. A ZIP range overrides its state default. Enter zero explicitly for a reviewed zero-rate destination. Production checkout blocks uncovered addresses. Changing the business profile, zones or tax rules invalidates earlier quotes.
6. Review an order and check the item subtotal, discounts, delivery, tax and final USD total. The server uses integer cents and rounds tax half up separately for discounted goods and taxable freight. Tax rates accept four decimal places. Tax is added to prices. Refunds issue credits against the original invoice.
7. **Financials** and the monthly **Tax & invoices** summary use store-local calendar boundaries. The CSV identifies the reporting time zone and currency. Underlying event timestamps, invoice issue stamps and audit logs retain UTC. Changing the time zone can regroup historical activity across calendar boundaries.

## Scope and verification

The tax rules support a single combined rate per destination for uniformly taxable goods. ZIP boundaries can differ from taxing jurisdictions. The store does not determine nexus, resolve street-level taxes, manage product exemptions or file returns. Use this configuration only where the merchant has verified that the rule fits the transaction. See the [New York tax department's jurisdiction guidance](https://www.tax.ny.gov/pubs_and_bulls/tg_bulletins/st/sales_tax_rates_additional_sales_taxes_and_fees.htm).

For a repeatable demo, set a parcel override of $3.25 for MA 02108 and a fictional 8.875% rate with exempt delivery. A $24.95 item should show $2.21 in sales tax and $30.41 total. These are test values. Run `python -m unittest checks.market_checks` and `npx playwright test --project=commerce` to exercise the local flows. The Stripe transport and Amazon responses are simulated. No merchant accounts, credentials or real payments are required for these checks.
