# Domain Automation — WENTIAN (read-only)

[Workflow & run history](https://github.com/initial2024/domain-automation/actions/workflows/wentian-monitor.yml)

## Status and scope

- **Automatic check:** daily at 02:17 UTC (10:17 Singapore, 11:17 Tokyo), plus manual Run workflow.
- **API:** GET https://dns.wwxx.uk/api/v1/domains using GitHub Actions secret WENTIAN_API_TOKEN (Bearer authentication).
- **Monitors:** domain inventory and expiry dates *if returned by the API*. Healthy (>30 days), warning (8–30 days), critical (0–7 days), expired, unknown.
- **Alert:** workflow fails on an expiring/expired domain, an empty inventory, or an API error. Results appear in the Actions Summary; repository notification settings determine email alerts.
- **Safeguards:** no renewal, DNS mutations, token logging, raw API responses, or domain names in public logs. Workflow permissions: contents read. Unit tests run before each API request.
- **Not yet available:** confirmed provider renewal endpoint, actual expiry response schema, and automated renewal. Never guess a renewal URL or assume a DNS edit extends a domain registration.

## Setup

Open [Repository secrets](https://github.com/initial2024/domain-automation/settings/secrets/actions) and add:

WENTIAN_API_TOKEN = the API token generated on the WENTIAN dashboard (not your password). Do not put it in commits, repository variables, or chat.

The first push with the monitor workflow triggers a run. Open the [Actions page](https://github.com/initial2024/domain-automation/actions/workflows/wentian-monitor.yml) and check the latest run's Summary. If authentication or response format differs, the run will show an actionable failure without revealing the token.

## Domain data handling

A public repository exposes workflow logs, summaries, and any artifacts. Only totals and health categories are printed; domain labels, full server responses and secrets are never written. Do not copy tokens into issues or screenshots.

**Public-repository scheduling limitation:** GitHub may disable scheduled workflows after 60 days without repository activity. A successful scheduled execution alone is not a guaranteed exemption. Check the Actions page periodically. Schedule delivery can also be delayed; it is not an expiry guarantee.

## Future renewal implementation

Add renewal **only after** verifying the provider's documented authenticated renewal endpoint, eligibility, response fields, and idempotency. Require explicit opt-in, test on a nonproduction domain, enforce a per-domain allowlist and a 7–30-day threshold, and verify the expiration date really increased before reporting success. No renewal behavior exists in this release.
