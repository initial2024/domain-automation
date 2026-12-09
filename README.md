# Domain Automation

Independent, public GitHub Actions repository for WENTIAN, SEUS, Forward Email and Transfur domain infrastructure monitoring. **Does not deploy or modify Orbit Mail.** Secrets are stored in GitHub Actions repository secrets, never in Git.

## Production workflows

| Workflow | Trigger | Mode |
|---|---|---|
| [WENTIAN monitor](.github/workflows/wentian-monitor.yml) | Daily 02:17 UTC and manual | GET only |
| [SEUS domain / DNS health](.github/workflows/seus-daily.yml) | Daily 02:43 UTC and manual | GET only |
| [SEUS Forward Email MX health](.github/workflows/seus-mail-health.yml) | Daily 03:13 UTC and manual | GET only |
| [Forward Email health](.github/workflows/forwardemail-daily.yml) | Daily 03:37 UTC and manual | GET only |
| [Transfur expiry health](.github/workflows/transfur-daily.yml) | Daily 03:53 UTC and manual | GET only |
| [Cross-provider mail onboarding](.github/workflows/mail-onboarding.yml) | Daily 04:11 UTC and manual | GET only; public DNS + account verification |
| [Unified renewal readiness](.github/workflows/renewal-readiness.yml) | Daily 04:29 UTC and manual | GET only; separate provider jobs |
| [Forward Email management](.github/workflows/forwardemail-operations.yml) | Manual; tests on code change | Read audit; guarded free registration |
| [SEUS guarded DNS MX / renewal](.github/workflows/seus-operations.yml) | Manual, plus test-only on push | Plan by default; writes double-gated |

[Actions dashboard](https://github.com/initial2024/domain-automation/actions)

The read-only checks use fixed HTTPS API endpoints, reject HTTP redirects, fail on unexpected schema, and never log tokens, domain names, private TXT contents, raw responses or mailbox credentials. They summarize only counts and timing. DNS synchronization failures and expiring domains raise GitHub Actions alerts, subject to GitHub notification preferences.

### Validated API capabilities (2026-12-09)

- WENTIAN: `GET https://dns.wwxx.uk/api/v1/domains` authenticated and parsed, 3 registered domains.
- SEUS: `GET https://s.eus/api/domains` authenticated, 2 registered domains, `expiresAt` and `daysToExpiry` present.
- SEUS: `GET https://s.eus/api/dns/zones` authenticated, 6 zones; `GET /api/dns/zones/{id}` returns records.
- At verification, 2 SEUS domains were healthy; 6 zones were readable; 3 zones had the complete Forward Email MX pair at priority zero, 1 zone had conflicting MX data, and 4 zones had a Forward Email TXT marker. **Counts do not identify which domains are affected.**
- The SEUS server's OPTIONS metadata advertises `POST /api/dns/zones/{id}/records`, `PATCH/DELETE /api/dns/zones/{id}/records/{recordId}` and `POST /api/domains/{id}/renew`. Availability of these methods is **not** proof of a validated production write-body schema, charging policy or successful renewal.

SEUS MX `content` may contain a numeric priority prefix, e.g. `0 mx1.forwardemail.net`, alongside the separate `priority` field. The monitors and guarded DNS planner normalize this representation before checking for duplicates.

### Forward Email and Transfur acceptance (2026-12-09)

- [Initial authentication acceptance](https://github.com/initial2024/domain-automation/actions/runs/48211311939): both API credentials returned HTTP 200.
- [Forward Email live monitor](https://github.com/initial2024/domain-automation/actions/runs/48211565504): 13 domains, 12 with both MX and TXT verification flags true, 1 with both false. These are provider-reported flags, not a live SMTP delivery test. Pagination is checked; DNS verification flags produce a warning, invalid response/unknown status fails the check.
- [Transfur live monitor](https://github.com/initial2024/domain-automation/actions/runs/48211565184): 1 domain, 359 days to earliest observed expiration, not permanent. The monitor classifies expired, <=7 days, <=30 days, healthy, permanent and unknown separately. Expiry warnings fail the check so they can trigger configured GitHub failure notifications.
- [Transfur contract discovery](https://github.com/initial2024/domain-automation/actions/runs/48211752182): authenticated documentation endpoints returned 404. OPTIONS returned 204 without Allow headers. No Transfur mutation endpoint or request body has been validated. No automatic renewal or permanent conversion is enabled. The account UI advertises these capabilities but does not establish the REST contract.
- Forward Email authentication uses the documented API: https://forwardemail.net/en/email-api . Paid-plan-only operations are not assumed available. No aliases or routes have been changed.

## GitHub secrets (private values)

Set only in [Actions repository secrets](https://github.com/initial2024/domain-automation/settings/secrets/actions):

- `WENTIAN_API_TOKEN`: WENTIAN / WENTIAN DNS REST token.
- `SEUS_API_TOKEN`: SEUS Community REST token.
- `FORWARDEMAIL_API_TOKEN`: Forward Email developer key, used as Basic authentication username with an empty password.
- `TRANSFUR_API_TOKEN`: api.pet key, sent as Bearer authorization only to the verified api.pet host.

Do **not** paste API tokens into public source code, repository variables, Actions input fields, pull requests, issues or public logs. Prefer read-only tokens for monitors when available. A single SEUS token with write scopes remains high impact if leaked.

## Guarded SEUS DNS or renewal action

Open [SEUS guarded operations](https://github.com/initial2024/domain-automation/actions/workflows/seus-operations.yml), select **Run workflow**.

- `operation=mx` checks whether an existing SEUS DNS Zone has both Forward Email MX targets and refuses to overwrite conflicting MX. An apply request attempts only the missing records, one by one, and rereads the Zone after each request.
- `operation=renew` checks a registered SEUS domain and only permits an attempted renewal within 0–30 days of expiry. It rereads the expiration date after POST and never retries an uncertain renewal automatically.
- `target_domain`: exact existing SEUS domain/Zone, e.g. `noviq.wwxx.uk`.
- `mode=plan`: default, GET only. No writes.
- `mode=apply`: writes require **all** of the following: GitHub actor `initial2024`, repository `initial2024/domain-automation`, repository variable `SEUS_PRODUCTION_WRITES_ENABLED=YES`, and exact confirmation text `APPLY:mx:<domain>` or `APPLY:renew:<domain>`. Renewal additionally requires `SEUS_RENEW_WRITES_ENABLED=YES`.

**Both write-enabling variables should remain unset until a safe test domain and the provider's write-body/billing rules have been verified.** The manual write paths are implemented but **have not been exercised on production SEUS resources**. The current integration is NOT approved for unattended DNS changes or renewal. It is not a substitute for renewing domains through the provider dashboard.

The manager **does not** bulk update DNS, remove existing records, or automatically modify Cloudflare/Orbit. It does not change anything on code push. Its preflight and dry-run logic have unit tests.

## Orbit Mail: integration boundary

The current Cloudflare D1 production database contains active, verified dynamic `admin_mail_domains` records using `forwardemail_webhook`. New SEUS mail domains are **not yet registered** merely by configuring MX and TXT. A complete integration requires:

1. Correct domain DNS MX, Forward Email TXT and verified forwarding destination.
2. Successful authenticated Forward Email webhook delivery into the existing Orbit Worker.
3. Runtime domain registration and actual inbound email receipt / D1 mailbox verification.
4. No release/deployment changes unless the deployed admin API proves dynamic registration unsupported.

This repo deliberately contains **no** Orbit production token, no direct D1 mutations, and no Worker deployment pipeline. A separate explicit, reviewed enablement path is necessary for an Orbit configuration write.

## Operational limitations

- Daily checks are not continuous. GitHub may delay scheduled jobs; on a public repository schedule workflows may be disabled after 60 days of inactivity. Confirm they continue running.
- SEUS mail MX readiness **does not** prove emails reach the intended Orbit mailbox. SMTP and webhook acceptance require a real end-to-end test.
- The SEUS REST public OpenAPI document lists community endpoints but not the complete DNS and renewal request schemas. The discovery phase validated GET responses and OPTIONS method availability; it did **not** submit production POST/PATCH/DELETE requests.
- Missing expiry / paginated responses cause checks to fail rather than pretend inventory is complete.

All four API credentials were successfully used in real GET requests on 2026-12-09. No token values, raw inventory responses, mail contents, or secret-bearing TXT values are intentionally logged. No paid service or provider write operation was enabled by this integration. Public repository status and Orbit production configuration remain unchanged.

## Cross-provider onboarding (2026-12-09)

The three requested domains are checked daily against Forward Email account flags, public MX/TXT records, and SEUS-assigned NS versus two recursive DNS resolvers. These checks are read-only and do not print private TXT values. The first live run found public DNS MX/TXT missing on all three, despite the earlier SEUS panel MX check passing. Do not add duplicate MX or activate Orbit prematurely.

The deployed Orbit Worker implements authenticated `POST /api/admin/pieterj-mail/domains` and `GET /api/admin/pieterj-mail/status`. Registration requires an administrator session and generates a pending random address; only a genuinely authenticated Forward Email webhook delivery can activate it. The UI supports the verification mail composer. No Worker deployment, direct D1 write, authentication bypass, or automated outbound mail is required by this monitor. See the production branch `vercel` document `docs/ADMIN_DYNAMIC_DOMAINS.md` for the authoritative flow.

## Renewal readiness and Forward Email management (2026-12-09)

The user reports that NS delegation approval is pending. Do not submit or change NS delegation, existing DNS records, forwarding routes or Orbit configuration while this is pending. Existing monitors are retained.

- [Unified renewal readiness](https://github.com/initial2024/domain-automation/actions/runs/48213953568): WENTIAN 3 domains / nearest 365 days; SEUS 2 / 1059 days; Transfur 1 / 359 days. All three read-only jobs and 40 tests passed. No domain was within 30 days of expiration. Thresholds are review windows, not provider eligibility guarantees. Unknown/conflicting expiration dates, expired records and 0–30-day candidates fail the respective job. Transfur permanent domains are excluded. No renewal writes are enabled.
- [Forward Email management audit](https://github.com/initial2024/domain-automation/actions/runs/48214046133): list endpoint still reads 13 domains. One pending target was skipped. For the 12 other domains, detail and alias endpoints returned access restrictions (HTTP 402 or 403); no reads of individual domain details or aliases have been accepted. Do not interpret this as a broken token, or upgrade a plan automatically. Free registration uses the documented POST /v1/domains contract with plan=free and catchall=false; duplicate domains are skipped and successful writes require fresh list verification. The actual POST has not been executed. Tests passed; live management read gate remains failed.
- Manual registration is restricted to the reviewed three-domain allowlist, main branch, owner initial2024, workflow_dispatch, explicit REGISTER_FREE:domain confirmation and FORWARDEMAIL_REGISTRATION_ENABLED=YES. Leave that switch unset until delegation approval and explicit registration authorization. No existing account/alias changes or paid-plan operations are permitted. Public workflow inputs and logs must never contain API credentials or webhook secrets.

No production DNS mutations, renewal, permanent-domain conversion, Forward Email account changes, or Orbit deployment were performed in this iteration.

## Final production safety gates

Pending delegation targets are enforced by the shared `scripts/operation_policy.py` hold list, including subdomains. A repository variable alone cannot override the hold. Explicit owner dispatch on main (including the triggering actor) is required for writes. MX plans refuse duplicate, disabled or conflicting records, recheck before each change and verify afterwards. Expiry unknowns now fail the WENTIAN monitor; SEUS expiry warnings and unknown dates fail its daily monitor. Forward Email management runs its unit tests on pushes, but live detail/alias audit is manual only because the existing account returned access restrictions. No previously verified read-only monitor is removed. Actual provider write contracts remain unverified; no automatic renewals, DNS writes, or paid changes are enabled.

### Generic DNS change preview

The existing SEUS operations workflow now supports `operation=dns-preview`, with `mode=plan`, `dns_action=create/update/delete`, `dns_type=A/AAAA/CNAME`, owner name and public IP/CNAME value (leave the value empty for delete). It reads the requested existing Zone, detects duplicate/disabled records and CNAME conflicts, and reports a prospective change or no-op. It **cannot apply** a change; TXT/MX/NS and ambiguous multi-value record sets are deliberately outside this planner. Pending delegation targets are blocked. Inputs are public; never put credentials, webhook URLs or TXT values in them.
