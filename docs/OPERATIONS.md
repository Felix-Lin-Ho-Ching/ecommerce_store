# Operating the store after migration 14

Start with the [feature report](STORE_FEATURES.md) and [deployment guide](DEPLOYMENT.md). Apply this migration on a copy first. Keep the prior release paired with its pre-migration database for rollback. The application refuses to start against a newer schema.

## Upgrading an existing store

- Back up the database and check the migration on a copy. The upgrade preserves current carts, orders, stock and conversations. An order conversation follows its owner, including a customer who claims a guest receipt. Older standalone inquiries have no verified owner. Staff can still see them in **Service desk**. Never assign them to a customer based only on an email match.
- **Service desk** lists open cases first. Use **Open cases**, **Closed cases** and the page links to navigate long queues. Each listed case loads its entire message history. Internal notes remain staff-only. The packing screen also has page controls.
- In **Purchasing**, check existing incoming offers against actual outstanding deliveries. Older receipts lacked a link to a specific offer, so the migration leaves those quantities unchanged. Going forward, each receipt for a SKU fills previous reservations first, then moves any excess from the current incoming offer to on-hand stock. Set additional incoming units separately for later deliveries.
- Limited employees can open **My tasks** even without access to other admin sections. This lets them complete their own assignments without broadening access to reports or other employees' tasks.

## Store setup

- Use **Admin → Launch & tasks** to review listing issues, missing configuration and work queues. Demo business and delivery examples do not establish launch readiness. Configure dispatch days and optional minimum and maximum transit days in **Service settings**. Dates are calendar days in UTC. Two zero values hide the arrival range. Shipping charged to shoppers comes from configured zones. Carrier quotes in the packing screen are for staff.
- **Products** handles photos and option edits. **Catalog tools** records evidence, schedules publication in UTC and imports CSV. Use these columns in a UTF-8 file of up to 500 main listing SKUs. Edit existing SKUs carefully because an import changes their current price and text. New SKUs start as private drafts with zero stock. Keep approval controls in the deployment environment.

  ```csv
  sku,name,category,series,description,feature,price_cents
  PAPER-1,Paper kit,Paper goods,Studio,Sample folding kit,One pack,1250
  ```
- **Purchasing** records receipts in whole purchase orders. Split a staged delivery into separate purchases. Stock is allocated to outstanding orders in order of reservation. Warehouse transfers preserve the total. Assembling a kit consumes components. Inspect waiting orders before moving or relisting incoming stock.
- **Packing & labels** supports keyboard scanners that finish with Enter. The count is a temporary aid. Review each parcel's actual quantities and tracking number before dispatch. Confirm individual packages when delivered. **Service desk** supports private notes and customer replies. Financial approval and refunds remain separate from accepting a return or cancelling dispatch.
- **Promotions & insights** uses anonymous event counts. These count actions, including repeat visits. Promotional credit is an account discount with at least 50 cents of goods left to pay. Use it separately from coupons and Amazon fulfillment. Only the addressed account can redeem a voucher. Promotional reminders require a saved-cart preference and confirmed newsletter subscription.
- **Bookkeeping** uses the store reporting time zone and amounts in cents. Deposits and fees are merchant-entered. Reconcile clearing entries to provider statements. The journal covers invoices, credit notes, entered expenses and settlements. Inventory valuation and cost estimates remain in Financials. Check categories and references before importing into accounting software.

## Team access

Use **Employees** to invite a limited staff member and **Launch & tasks → Staff permissions** to grant specific sections. A permissions change invalidates current sessions. Administrators have broad rights. The primary admin retains control of the store. Protect key management separately from store administration.

Provision one independent authenticator secret per administrator, driver and staff member. The [TOTP implementation](https://www.rfc-editor.org/rfc/rfc6238) accepts six digits with SHA-1 and 30-second periods. Generate a 20-byte random secret privately and encode it as 32 uppercase Base32 characters. Put the email-to-secret mapping into `STAFF_TOTP_KEYS_JSON` via the service manager. Configure the same secret in the person's authenticator. Never put the mapping in Git or an audit export. Verify each sign-in privately before setting `STAFF_MFA_REQUIRED=1`. Synchronize the host clock. For lost devices, verify identity independently, revoke sessions, rotate the affected secret and restart. Keep an authorized recovery operator with access to the secret store.

## Provider connections

- In demo, mail stays local. In an approved test environment use the configured SMTP sender and a controlled inbox. A free SMTP account such as Brevo can supply the settings in [the environment template](../.env.example). Configure [transactional events](https://developers.brevo.com/docs/transactional-webhooks) at `/api/mail-events` with the Authorization header set to Bearer followed by a space and the random `MAIL_EVENTS_KEY` of at least 32 characters. Test bounces, complaints, delivered events and unsubscribe handling. Review suppression and queued failures before enabling campaigns.
- Leave `SHIPPO_TOKEN` empty to simulate labels in demo. A Shippo test token in demo enables external test calls with the order and business addresses. Only use fictional data there. Live purchases require a non-demo instance, a live token and explicit `SHIPPO_LIVE=1`. Request [rates and labels](https://docs.goshippo.com/guides/generate-shipping-label) with the packed dimensions and weight. Approve an eligible case before generating a [return label](https://docs.goshippo.com/shipments/returns). Reconcile an uncertain response with the carrier dashboard before unlocking it. Record any external cost manually when reconciling. Test tracking and label links before rollout.
- No payment, bank or carrier credentials ship with this release. Follow the original provider approval steps separately.

## Hosting, monitoring and recovery

The [systemd unit](../deploy/store.service) and [Caddy configuration](../deploy/Caddyfile) are Linux deployment templates. Adapt the paths, service user, private vault mount, hostname, trusted monitor IP and edge limits. Validate both configurations on the target host before activation. Keep service secrets in a private file. Use a single process and set `PORT=3000` for these templates.

Set `OFFSITE_BACKUP_DIR` to a separately mounted private encrypted destination outside the release. Verify the mount at startup and monitor it independently. Snapshots are checked after copying. Arrange retention, storage limits and deletion with the operator. Confirm successful backups and worker activity, then enable `STORE_MONITORING=1` to include a stale backup, stalled worker, delayed email or low disk space in readiness checks. Set `STORE_ALERT_EMAIL` for operational alerts. The store's own mail queue cannot warn of a complete outage.

Run the independent [health probe](../deploy/monitor.py) every few minutes on another host using the real HTTPS origin. Without the optional flag it only returns health and an exit status. To enable notifications, provision separate SMTP settings and a private writable state path on that host. The probe emails on failure and recovery transitions. Test both and monitor the scheduler itself.

```sh
python deploy/monitor.py https://shop.example.invalid
python deploy/monitor.py https://shop.example.invalid --email-state /var/lib/store-monitor/status
```

Run `python -m checks.rehearse` for a disposable loopback load and two-copy recovery test. Run `npm run build` for the packaged synthetic live-mode restore test. Neither contacts a real provider. Rehearse [production restore](DEPLOYMENT.md) from the external vault in an isolated environment. Review scheduled listings, active staff, consent, pending labels, open orders, balances and provider activity before resuming work. No production host or live provider has been verified here.
