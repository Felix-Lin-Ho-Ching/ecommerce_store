# Store walkthrough and launch checks

18 December 2026 · US demo · Development branch

## US restrictions on a disposable demo

1. Use a fresh demo and a fictional standard product. In **US market → Product restrictions** choose store stock, enter age 21, a fictional warning and an exclusion for MA Boston. Save and refresh the product page. Check the warning and age message.
2. Add the item to a cart. At checkout, verify an unchecked confirmation stops review. Confirm and try Boston, MA 02108. The order must remain blocked. A changed city with that ZIP must stay blocked.
3. Use a different fictional, eligible address with a configured shipping zone and test tax rate. Verify the final USD total. Change the review to hold in another tab. An earlier quote must fail at checkout.
4. Review a standard item and place a fresh demo order. Confirm the receipt, dispatch, shipment email, tracking and state report. Repeat with a second order, this time placing the item on hold before dispatch. A paid order must remain blocked from dispatch and eligible for refund review.
5. Verify the public footer has no staff links. Check that US policy drafts cannot publish with unfilled instructions. Confirm that an unreviewed item stays unavailable in a separate non-demo test environment.

## Release regression on a private demo

- On a phone-sized screen, open and dismiss the menu. Choose a single-option item, verify there is no redundant option selector, set quantity to two and immediately open the cart. Confirm the badge and line total agree. Change quantity, open checkout immediately and verify the new quantity. Remove the item and check the empty state.
- Review a fictional cart with a state minimum above the default age. Change states, check that any obsolete affirmation clears and check the policy box independently. An unavailable delivery service must never produce a payable quote.
- Verify the order summary has a thumbnail, readable unbroken price and a return-to-cart link. Confirm the checkout has no main navigation or footer. On physical iPhone and Android devices, record the browser version, input zoom, autofill and keyboard behavior.
- Run the [gateway simulations](../checks/release_checks.py) locally. For external acceptance, use a separately authorized staging environment and record non-sensitive provider test references, message delivery and alert results. Never copy credentials or card data into the report.

## Try the new owner and shopper tools

Use fictional data. Keep the payment simulator enabled. Leave external shipping credentials empty.

For an example with photos, videos and prices, start [Cove & Clay](../README.md#furnished-sample-storefront). Check the homepage film and the filters for three art prints, three ceramics and two textiles. Choose **Harbor Hours** and switch sizes. Its price should change from $28 to $46. Open **Our studio** and **Help** from the navigation and footer.

For a guest checkout, add just **Coastal Light** and enter Alex Test, alex@example.test, 1 Test Street, Boston, MA 02108. The initial demo rates give $24 plus $9.95 delivery and $0 tax. Check the item photo, quantity and subtotal. Verify an unchecked terms box prevents review. Accept the demo terms, review the order and continue to the simulated payment page. Choose **Simulate decline** and retry once with **Simulate payment**. Check for a single paid order at $33.95.

To try the gallery, open **Products → Gallery** for a sample listing. Upload a photo and MP4 together, move the video to the second position and choose the new photo as the main image. Reload the collection and open the product. Check the cover, play the video and switch to another photo to stop playback. Swipe or use the arrow keys. Open **Full screen → Zoom in**, pan with the keyboard and use Escape to close.

1. Open **Admin → Launch & tasks**. Set a two-day dispatch target and a two-to-four-day transit range. On a phone, use the section picker below the store logo.
2. In **Products**, save a draft with an original image. Confirm it stays hidden. Use **Catalog tools** to add evidence and a barcode, then list the product. Set stock through Inventory. Check that a sold-out cheaper option does not lower the advertised price.
3. Add two items from two tabs, refresh the cart and verify the combined total. Archive one listing, then reopen the cart and check that the warning and revised total agree. Restore the listing.
4. Review a checkout with an eligible address and confirm the dates and total. Use a separate paid demo order for each of cancellation, replacement and partial dispatch. Confirm that a pending cancellation enters the refund review queue.
5. In **Packing & labels**, scan a wrong SKU followed by a correct one. Print the slip. Dispatch one unit per parcel with distinct tracking numbers. Confirm delivery of only the first parcel, verify the order remains open, then confirm the last.
6. Submit an exchange as a signed-in buyer. Add a private staff note and a public reply. Verify only the reply reaches the buyer. Approve a replacement and confirm stock changes once. Publish a buyer review and check its storefront visibility.
7. In **Purchasing**, receive two separate lots against an outstanding preorder. Check that the first receipt remains allocated and the order cannot ship until complete. Reconcile costs in **Financials** and export a journal from **Bookkeeping**.
8. Invite limited staff, grant one section and verify access from a separate browser profile. Test the deployment-specific steps in the [operator guide](OPERATIONS.md) on the intended host.

## Regression checks for the eight review findings

Use a separate disposable store and fictional customers for these checks. The automated tests in [operations checks](../checks/operations_checks.py), [commerce browser tests](../checks/commerce.spec.mjs) and [storefront tests](../checks/storefront.spec.mjs) exercise the same scenarios.

1. Submit an inquiry, delete the disposable account and create another at the same address. The new account should see no earlier conversations or labels. A guest return becomes visible only after a verified receipt claim.
2. Offer five incoming units with no on-hand stock. Reserve two and receive all five across one or more receipts. The catalog should show three remaining and refuse an order for four. Closing the offer must survive cancellation of an older preorder.
3. Open a saved address in one tab and sign out or delete the account in another. The first tab should clear the address. Verify that an expired session also clears on return to the tab.
4. Open Privacy and check the explanation of server cart storage, the guest cookie, 30-day cleanup and carrier data sharing.
5. On two signed-in devices, review two units on the first and add one on the second. The first device should require another review. An item added while payment is being confirmed should remain in the cart.
6. Use a different receipt email on an account order. Return conversations should follow the order owner. The other account should have no thread.
7. Assign a task to a limited employee. Verify completion in **My tasks** and that another employee cannot see or complete it.
8. Place an outstanding inquiry behind 300 newer closed cases. Verify open-first sorting, the open filter, pagination and earlier messages in the conversation.

## Check the store identity

For an empty store whose edits survive a restart, use the [standard local preview](../README.md#preview) with a dedicated database. Open `/admin` and use the demo credentials shown on the sign-in page. Select **Overview → Edit store name**. Enter a name, leave the title suffix blank, and change the empty cart message. Save a draft. A separate visitor should see the previous title until you choose **Apply to demo**. Refresh the homepage, cart and admin panel. Check the new name after a restart with the same database. The admin sign-in page uses the applied identity. Customer accounts must have no editor access.

Check the [current feature report](STORE_FEATURES.md) before choosing further scenarios. Use a different browser profile for each shop if running both on the same host.

To reopen the [persistent local admin preview](http://127.0.0.1:4330/admin?section=editor&panel=brand) after the server stops, run the following in a new PowerShell window in this repository with no live credentials set. This uses the separate demo file under `work`. It is for fictional data only.

```powershell
$env:DEMO_MODE = '1'
$env:DEMO_SAMPLE_CATALOG = '0'
$env:MCF_MODE = 'disabled'
$env:STORE_MARKET = 'US'
$env:DATABASE_PATH = "$PWD\work\owner-preview.sqlite3"
$env:PORT = '4330'
.\.venv\Scripts\python.exe server.py
```

## Disposable shopping test

Start with this disposable store. All payments and Amazon responses are simulated. Use fictional details and addresses ending in `.test`. A fresh process starts with a new database. Do not use it to prepare a catalog you want to keep.

### Start the demo

From PowerShell in the project folder, with the project's Python dependencies installed, run

```powershell
$env:FOAMFIELD_QA_PORT = '4329'
.\.venv\Scripts\python.exe -m checks.mcf_demo --us --shopping
```

Open the [Sky puzzle](http://127.0.0.1:4329/products/toy-11111111111111111111) and the [staff dashboard](http://127.0.0.1:4329/admin) in separate browser profiles, such as a normal window and a private window. Stop the command with Ctrl+C to discard the test store. This fixture contains one fictional puzzle with a plain teal placeholder.

## First walkthrough

| Step | Do this | Expected result |
| --- | --- | --- |
| 1 | Sign in as the seeded customer `buyer@fixture.test` with `fictional-buyer`. Open the Sky puzzle and put two units in the cart. Refresh. | Two units at USD 12 each. Subtotal USD 24. |
| 2 | Enter Sam Example, 1 Example Way, Boston, MA. Try ZIP 10001, then 02108. Choose parcel delivery. | The mismatch is rejected. With 02108, shipping costs USD 9.95 and the total is USD 33.95. The fresh fixture uses a zero demo rate. |
| 3 | Change quantity after reviewing, then review two units again. Simulate a decline and then a successful payment. | Totals update. Only one payment succeeds. The cart clears and tracking and an invoice are available. |
| 4 | Sign in to the dashboard as `dispatch@foamfield.test` with `demo-dispatch`. Check Payments, Orders and inventory. | One paid order. Ten units remain. No external payment or shipment occurs. |
| 5 | Use Shipments to dispatch with a fictional carrier and tracking number. Confirm delivery. Reopen tracking as the buyer and request a return. | The customer sees delivery and the return request. The staff order shows the reason. |
| 6 | Issue a partial refund for one damaged puzzle. Leave **Restock inspected items** unchecked. Refund the balance, then restock the remaining inspected unit. | Eleven units are sellable. Refunds total USD 33.95. The damaged unit still accounts for USD 4 of goods cost. Repeating restock must fail. |
| 7 | In the editor change a heading, undo and redo, reload and preview on mobile. Try a scheduled release and cancel it. | Draft edits recover. The storefront is unchanged until an explicit application or release. |
| 8 | Repeat the customer steps using keyboard navigation and a narrow viewport. Check focus, error messages, text size and ability to return to the cart. | All controls are reachable and the order can be reviewed without sideways scrolling. |

Record the commit, environment, device, browser, expected result and observed result for each failure. Include a redacted screenshot. Keep links with tokens, passwords and real customer details out of issue reports. Demo mail stays local. Test actual delivery and guest receipt recovery separately in an approved staging inbox.

## Open launch checks

These IDs match the expanded 14 December audit at `c2b9586`. Its evidence is preserved separately. Local checks help prepare for these decisions. Each row still needs evidence from the indicated environment or owner.

| Audit checks | Local evidence or change | Remaining acceptance |
| --- | --- | --- |
| L01–L03 | Private repository and local fixture. | Owner verifies control of services, entity and permitted markets, suppliers, real products and image rights. |
| L04 | Archived or inactive products block dispatch. Historical SKUs cannot be renamed on the sold variant. | Drill a recall across batches, existing sessions, carriers and already submitted Amazon orders. Batch and serial tracing remain open. |
| L05–L06 | Policy controls, ZIP checks and sales tax fixtures. | Approve actual policies, audience, warehouse footprint, taxability and destination rules. |
| L07–L09 | Isolated demo, restore checks, paused restored jobs, admin counts for payment exceptions and pending age. | Verify production serving, staff authentication, encrypted offsite recovery, alerts and incident ownership. |
| L10–L11 | Product approval checked at quote and checkout. Tests cover a below-minimum total and 99 and 100 products with shipping. | Verify real SKUs, settlement settings, provider limits and actual staging receipts. |
| L12 | Retry the original request after a lost response. Test the same provider key, one reservation, a fresh review, mismatched provider data and one release on expiry. | Rehearse lost replies, session lookup, cancellation and late webhooks on the authorized test account. |
| L13 | Late failed refunds create an exception and retain the credit owed. Duplicate notices cannot issue another credit. | Finance verifies settlement, customer repayment and any correcting document. Recording a reference moves no funds. |
| L14 | Signed review events block dispatch and new Amazon submission. | Verify review and dispute subscriptions, deadlines, delayed events and handling of work already sent. |
| L15–L16 | Receipt-bound guest order claim, private tracking, invoice isolation and return notification. | Verify delivery, sender identity, support replies, retries and claim expiry in controlled inboxes. |
| L17–L19 | Shipment events, cancellation after approval withdrawal and mixed-condition returns. | Check promises, delay decisions, carrier evidence, damaged stock and ownership of every paid cancellation. |
| L20–L21 | Real catalog ID formats and mock terminal shortfall credits. Missing units cannot become local stock. | Verify real mappings, FBA quantities, provider exceptions and replacement or refund decisions. |
| L22 | Non-demo campaigns require a sender and postal address. Consent checked at dispatch. | Verify sender, address, approval process and suppression on actual mail. |
| L23 | Financial reporting, credit, cost and reconciliation fixtures. | Reconcile fees, settlements, bank deposits, unresolved refund liabilities and exceptions. |
| L24 | Local browser checks and the walkthrough above. | Complete a human review on the final design, including assistive technology, rollback, incident response and owner approval. |
