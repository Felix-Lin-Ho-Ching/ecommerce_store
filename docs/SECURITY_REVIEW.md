# FOAMFIELD security review

## Amazon MCF follow-up on 13 December 2026

The [MCF checks](../checks/mcf_checks.py) use temporary SQLite databases, fictional recipients and simulated transports. They cover token renewal, fixed hosts, credential redaction, mode isolation, approval and inventory mismatches, payment replay, concurrent claims, uncertain submission, partial packages, cancellation, administrator-only actions and customer visibility. The [browser test](../checks/mcf.spec.mjs) exercises a synthetic puzzle through the dispatcher and checkout screens. The [contract check](../checks/mcf_models.py) validates seven examples against pinned public Amazon models.

The store defaults to disabled mode. Production needs explicit flags, an independently verified grant fingerprint, active AU marketplace participation, merchant credentials, private approval records, dispatcher enablement, matching inventory and a valid offer. The worker rechecks paid order identity and eligibility before a submission. Unknown submission results use the original reference for reconciliation. A second ambiguous submission followed by a missing reference stops further submission. Only fixed error codes are recorded. See [operations and recovery](../AMAZON_MCF_SETUP.md#troubleshooting-and-recovery).

These checks cannot attest merchant authorisation, physical goods, provider availability, live payment, SMTP delivery, infrastructure controls or production recovery. Authorised sandbox testing, secure operation and commercial acceptance remain open.

## Original review scope

Reviewed on 9 December 2026 on `dev/frontend-maintenance`, starting at `d779c4c0ec60d0bf926940a6faa5346ea97edfa6`. The assessment combined source review, redacted Git history scanning, dependency advisories and defensive checks against a loopback demo. The checks used fresh temporary databases, fictional identities, generated credential markers and inert content. Tracking records were seeded directly for read-only checks. No payment, replenishment, order processing, employee dispatch or shipment endpoint was exercised.

Updated on 12 December 2026. The [recovery and access review](#12-december-recovery-and-access-review) covers the current demo. Earlier results below describe the versions tested on those dates.

## Findings

The initial two reviews recorded 1 High, 7 Medium and 3 Low findings, with zero Critical findings. The [data privacy review](DATA_PRIVACY_REVIEW.md) includes the three `PRIV` findings and cross-references the security findings without counting them again.

| ID and severity | Affected component and evidence | Impact | Remediation status and remaining limits |
| --- | --- | --- | --- |
| SEC-01 · High | Demo startup in `server.py`. The prior CLI listened on all interfaces while the repository documented working demo staff sign-ins. Demo staff seeding accepted live staff settings, and either mode could open an explicitly configured SQLite path. | An exposed demo could grant staff access using published sign-ins. A misconfigured demo could expose previously stored customer or staff records. | **Fixed for application startup.** Demo CLI listens on IPv4 loopback, fresh demo staff use fictional defaults, and SQLite mode is recorded and checked before schema and staff writes. Scheduled deletion and the restore utility verify the demo mode marker. Existing unmarked databases require an operator to verify their origin and classify them once. Reverse proxies and tunnels can still make the demo reachable. Existing database contents were outside the assessment. |
| SEC-02 · Medium | `/api/track` used the general order serializer for anyone holding the link, including `proof`, `carrier`, `return_reason` and the tracking token. The notes are free text. | A shared or retained link could disclose a recipient, a delivery instruction, an external parcel reference or a customer's return explanation. | **Fixed for the bearer response.** Public tracking shows status and history, and `return_requested` preserves the return button state. The account used at checkout can see recorded notes after sign-in. Staff retain their existing authorized views. Guest orders have no account identity, so guest links show status without notes or carrier references. The order summary and timeline remain accessible to anyone with the bearer link. |
| SEC-03 · Medium | Static file routing in `server.py`. Resolved-path containment was present, but any regular file under `public/` could be served. | A draft, data export or local configuration file copied to `public/` could be exposed accidentally. | **Fixed in the application.** The route serves reviewed filenames at their canonical paths. The gallery route matches its expected URL shape. Direct requests for fixture drafts, CSV, JSON and non-public repository paths returned 404. Public files on a separate web server and filesystem permissions were outside the review. |
| SEC-04 · Medium | Application and HTTP error handling. Unexpected exceptions printed tracebacks. The standard library's protocol error handler could include request-derived text in logs and responses. | Request data, tracking identifiers or implementation details could reach logs or error responses. | **Fixed in app-managed request and cleanup errors.** HTTP protocol errors use standard messages. A deliberately injected internal exception produced a generic 500 and a fixed log entry. An injected cleanup failure also produced a fixed log entry. Tests checked that submissions and tracking lookups omitted synthetic contact data, request text and credentials from app-managed logs. Proxy and hosting access logs and their retention remain outside the tests. |
| SEC-05 · Medium | Newsletter and interactive forms relied on JavaScript to prevent native submission. The static newsletter form had the browser's default GET method. | A failed or disabled script could place a submitted email in the URL, browser history and request logs. Other form defaults could add credentials or request text to the URL. | **Fixed.** Forms that collect contact details, credentials and request text default to POST. With JavaScript disabled, Chromium sent the newsletter request to `/api/subscribe` without a query string. The API returned its expected 403 for a non-JSON submission. The usual JSON submission is covered separately. |
| SEC-06 · Medium | Account creation in `/api/signup`. Before the follow-up, an existing email returned 409 and a new email returned 200 with a session cookie. | The observable response could reveal whether an address was already associated with an account. | **Public disclosure mitigated.** Demo registration requires a private invitation bound to a fictional address. Uninvited requests return a generic 403 without a session cookie. Public live signup is disabled. Mailbox verification and an external mail provider remain prerequisites for restoring live self-service registration. |
| SEC-07 · Low | Session cookie attributes and response caching. Session creation already used `HttpOnly` and `SameSite=Lax`; clearing the cookie used different transport attributes. HTML and authenticated media lacked `no-store`. | An HTTPS preview could receive inconsistent cookie attributes, and clients could retain private HTML or media unnecessarily. | **Fixed at the origin.** Cookie creation and clearing share one policy. `Secure` follows live mode or the configured HTTPS public URL. HTML, JSON and database-backed media use `no-store`. The tests checked headers on loopback and confirmed that expired sessions stayed invalid after restore. Proxy logging, TLS termination, browser history and prior cached copies remain outside this control. |
| SEC-08 · Low | Browser rendering. The store locator escaped visible text and encoded directions, but HTML had no Content Security Policy. A checkout dialog inserted operator-configured postcode text into HTML without escaping it. | Missing defense in depth increased the consequences of a future escaping mistake. The postcode path required control over configuration. | **Fixed for the observed gap.** HTML now restricts scripts, frames, base URLs and form destinations with CSP, and the postcode display escapes text. Chromium rendered inert listing markup and quotes literally and generated the intended Maps URL. Other dynamic sinks and user agents were outside that targeted security check. |

### SEC-06 follow-up results

Demo signup now requires a 30-minute, single-use invitation issued locally for a `.test` address. The database stores a verifier. Issuance replaces any prior invitation for the same address and refuses an existing account. Redemption requires the private code and bound address before account creation or session issuance. [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#authentication-and-error-messages)

- For a registered customer, an unknown address, a dispatcher and a driver, signup attempts without a valid code returned identical status, body and headers apart from `Date`. None set a cookie or returned a redirect. Failed sign-ins also returned the same 401 across the four identities. The captured output contained no synthetic address or password.
- The operator command issued an invitation on a temporary demo database and refused to run under live configuration. The HTTP checks rejected a mismatched address, expired code, replaced code and reuse. A valid invite created a customer session. Browser testing verified the masked invitation field and generic denial. The live signup guard was exercised with the mode flag disabled in the loopback fixture.

Keep invitations private and restrict the demo to local operators and participants. Timing distributions and live mailbox delivery were outside verification. Before enabling self-service registration, an operator must supply and review mailbox verification, uniform unauthenticated responses, provider handling and retention, and protections against automated mail requests. The [data privacy review](DATA_PRIVACY_REVIEW.md#proposed-retention-and-deletion-requirements) covers the remaining retention decisions.

## Credentials, uploads and dependencies

- **Credential exposure.** Server configuration reads staff and payment secrets from environment variables, and customer passwords use salted scrypt hashes. The committed `@foamfield.test` passwords are known demo fixtures. A redacted Gitleaks 8.30.1 scan found zero matches in the local Git history. Public response checks found zero generated environment markers. Scanner rules do not cover every secret format, and this review did not read private local environment files, remote secrets, GitHub artifacts or backups. [Gitleaks](https://github.com/gitleaks/gitleaks)
- **Image uploads.** Source review confirmed dispatcher authorization, format restrictions to JPEG, PNG and WebP, a 5 MB decoded size limit, a 24 megapixel limit, and re-encoding onto a new RGB canvas. A synthetic PNG containing a fictional author marker was normalized into a 1,200 px-wide WebP and the marker was absent. A benign SVG was rejected, an unauthenticated upload was denied, and archived photos required dispatcher access. Content in pixels, concurrent decoder load, metadata variants beyond the fixture and native image library bugs remain outside coverage.
- **Dependency advisories.** `npm audit --json` returned zero vulnerabilities for 50 locked development dependencies. `pip-audit` 2.10.1 reported zero for the sole Python requirement, Pillow 13.0.0. `pip check` found no broken requirements. These results cover published advisories known to those feeds. Python itself, bundled native libraries, browsers, GitHub Actions and the deployment OS were outside the advisory scan. [Pillow advisories](https://github.com/python-pillow/Pillow/security/advisories)

## Verification

| Command or check | Observed result |
| --- | --- |
| `python checks/security_checks.py` | 8/8 passed on Windows with Python 3.12.13. The first run passed the assertions, then failed during teardown because SQLite request connections still held the fixture database open. Explicit connection closure resolved the cleanup error. |
| `npm run check` | Static validation passed for 3 JavaScript files and 3 stylesheets. Playwright passed 66/66, including the existing 64 non-transactional checks and the two new Chromium checks. Existing coverage included 8 HTML routes, 22 bundled assets, and the Chromium, Firefox and WebKit storefront matrix. |
| `gitleaks git --redact=100 --log-opts=--all` | Zero findings in locally reachable Git history. The staged diff was also checked in redacted mode. |
| `npm audit --json`, `pip-audit --disable-pip --no-deps -r requirements.txt`, `python -m pip check` | Zero reported vulnerabilities and zero broken requirements. |

These results cover the isolated demo and the reviewed source paths. Live services, TLS and proxy configuration, retention and deletion operations, and commercial transactions remain unverified. Production readiness was outside the assessment.

### 10 December follow-up verification

| Check | Observed result |
| --- | --- |
| `python checks/security_checks.py` | 13/13 passed. Coverage added registration response parity, invite lifecycle, session expiry and legacy migration, and backup isolation. Existing protected order, public data, image and error fixtures passed. |
| `npm run check` | Static validation passed. Playwright passed 67/67, including the 64 existing non-transactional checks and 3 Chromium privacy checks. |
| `git check-ignore` | Matched all four synthetic paths for a demo SQLite file, WAL, shared-memory sidecar and backup under `work/`. |

All runtime tests stayed on loopback. No payment, commercial order processing or distribution endpoint was invoked. Account enrollment on a live service, host file controls, backup encryption and deletion remain outside the verified scope.

### Demo privacy and recovery verification

| Check | Observed result |
| --- | --- |
| `npm run check` | Static validation passed for 3 public JavaScript files and 3 stylesheets. Playwright passed 67/67, including the HTTP contract test, 63 cross-browser storefront checks, and 3 Chromium privacy checks. |
| `python checks/security_checks.py` | 20/20 passed. The original 13 defensive checks passed, with 7 new checks for cleanup boundaries and retries, transactional rollback, setting validation, legacy retention, disclosure and isolated restoration. |
| Synthetic filesystem access | The snapshot was accessible to its owner. An unprivileged Linux account and a restricted Windows token were each denied read and write access to separate protected fixtures. Both could open their control files. |
| SQLite restore | A separate restore verified the snapshot integrity and preserved the source bytes. The restored application denied expired and formerly valid snapshot sessions and invitations, accepted new credentials, and reapplied the retention cutoff. |
| Redacted Gitleaks and staged diff review | Zero matches in the staged changes or locally reachable history. The staged data fixtures use fictional addresses and generate credential markers at runtime. |

Review the open hosting-level encryption, permissions and recovery requirements in the [data privacy review](DATA_PRIVACY_REVIEW.md#open-hosting-and-recovery-requirements). Commercial requirements and the associated external dependencies are tracked in [feature status](FEATURE_STATUS.md#outstanding-commercial-requirements).

## 12 December recovery and access review

The review started at `21f96e4` on `dev/frontend-maintenance`. All runtime checks used disposable, synthetic loopback fixtures. Four focused checks failed before correction and passed afterwards.

| Finding | Before correction | Verified outcome and limits |
| --- | --- | --- |
| SEC-09 · Restored passwords | A customer signed up with a generated password. After backup, the test replaced the source salt and hash and invalidated its session directly in the fixture. The source rejected the old password. Restoring the snapshot and starting twice brought back a 200 login with that password. | **Fixed in the demo utility.** Restored accounts retain IDs and roles but lose their salts and hashes. Both customer passwords and both default staff passwords returned generic 401 responses without a cookie. The unchanged source still accepted the later password. Sessions and invitations are removed. Missing staff are not reseeded. |
| SEC-10 · Copied order links | A pre-restore bearer link still returned 200 on the copy. Bearer summaries included discount codes. | **Mitigated.** Restored guest and account links returned 404. Distinct new tokens returned 200, preserved account associations and omitted tokens and contact details from summaries. Non-owners see the discount amount only. General expiry, guest reissue and revocation across independent copies remain open. |
| SEC-11 · Driver data exposure | The assigned-order response included completed and parcel records and used the dispatcher serializer. An unrecognised role fell through to the all-orders query. | **Fixed for the orders read route.** Only active paid local assignments and delivery fields reach the driver. The synthetic unknown role received 403. Dispatcher and customer controls passed. No dispatch or shipment action was submitted. |
| SEC-12 · Demo contact intake | Inquiry forms requested fictional details, but several accepted external email domains. | **Mitigated.** All seven inquiry routes and newsletter signup reject outside domains in demo mode. A direct validation check rejected the same address before demo checkout touched the database. Free text and uploads can still contain identifying material. |

The [restore command](../checks/demo_restore.py) works on a closed synthetic snapshot. It refuses unexpected triggers, checks credential removal and integrity, and publishes only the finished file. Source and destination sidecar tests preserved the fixture files. A deliberate missing table caused a clean failure with no destination. The old hash and bearer markers were absent from the tested copy. These checks cannot establish secure erasure of earlier files or protection of raw backups.

The [offline reactivation command](../checks/demo_reactivate.py) accepts only a locked fictional account on a marked demo restore. The operator must verify the saved role and eligibility independently. Tests used mocked hidden prompts and generated credentials. The approved customer could log in after restart and could not access the dispatcher directory. A separately approved dispatcher regained access with a fresh password. The command refused live mode, a live marker, a regular demo, unknown addresses and repeat activation. The public signup path cannot reclaim an existing account. See [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#authentication-responses) and [least privilege](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html#enforce-least-privileges).

### Verification on 12 December

| Check | Observed result |
| --- | --- |
| `python checks/security_checks.py` | 25/25 passed on Windows with Python 3.12.13. Five additional tests cover changed passwords, selective reactivation, restore failures, link rotation and driver access. |
| `npm run check` | JavaScript syntax and Stylelint passed. Playwright passed 71/71 across 63 storefront checks, 7 Chromium privacy and regression checks and 1 HTTP contract check. The HTTP check included eight routes, 22 assets and the 16 image and font hashes in the [register](ASSET_LICENSING_REGISTER.md). |
| Redacted Gitleaks 8.30.1 and personal data review | No secret findings in local history or the staged changes. Text and path checks covered email addresses, Australian phone and street patterns, home paths, bearer links, card-like values and data or secret files. Contact matches were fictional fixtures. The original commits contain contributor email metadata. The documented staff passwords are public demo fixtures. |

Scanning is heuristic. The checks excluded private configuration, ignored operator data, hosted logs, remote secrets and external backups. No production service, payment gateway, fulfilment or distribution integration was activated. See [backup privacy and remaining requirements](DATA_PRIVACY_REVIEW.md#sqlite-and-backup-controls).
