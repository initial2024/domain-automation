#!/usr/bin/env python3
"""Read-only daily SEUS domain and DNS health monitor.

Official verified GET routes:
  https://s.eus/api/domains
  https://s.eus/api/dns/zones
Never logs tokens, domain names, DNS record contents, or raw API payloads.
Never mutates DNS or renews a domain.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

HOST = "https://s.eus"
PATHS = ("/api/domains", "/api/dns/zones")
WARNING_DAYS = 30
CRITICAL_DAYS = 7


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api_get(token, path):
    if not token:
        raise ValueError("SEUS_API_TOKEN is not configured")
    if path not in PATHS:
        raise ValueError("API endpoint not explicitly allowed")
    req = urllib.request.Request(HOST + path, method="GET", headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "domain-automation/read-only-capability-probe",
    })
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
            raw = r.read(1000001)
            if len(raw) > 1000000:
                raise ValueError("SEUS API response too large")
            if "json" not in r.headers.get("Content-Type", "").lower():
                raise ValueError("SEUS API returned non-JSON content type")
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise ValueError("SEUS API returned HTTP %d" % error.code) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("SEUS API unavailable") from None
    except (json.JSONDecodeError, UnicodeError):
        raise ValueError("SEUS API returned invalid JSON") from None


def items_from(response):
    if not isinstance(response, dict) or not isinstance(response.get("items"), list):
        raise ValueError("SEUS API schema changed: expected items array")
    if response.get("success") is False or response.get("ok") is False:
        raise ValueError("SEUS API reported failure")
    items = response["items"]
    if not all(isinstance(x, dict) for x in items):
        raise ValueError("SEUS API schema changed: invalid item")
    total = response.get("total", len(items))
    if isinstance(total, bool) or not isinstance(total, int):
        raise ValueError("SEUS API schema changed: invalid total")
    if total != len(items):
        # Never silently miss domains because of paging.
        raise ValueError("SEUS API pagination detected; refusing incomplete monitoring")
    return items


def parse_expiry(value):
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def calculate(domains, zones, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    counts = {
        "domains": len(domains), "zones": len(zones), "healthy": 0,
        "warning": 0, "critical": 0, "expired": 0, "unknown": 0,
        "bad_status": 0, "domain_sync_errors": 0, "zone_sync_errors": 0,
        "empty_zones": 0, "date_mismatch": 0, "nearest_days": None,
    }
    for item in domains:
        date = parse_expiry(item.get("expiresAt"))
        if date is None:
            counts["unknown"] += 1
        else:
            days = (date - today).days
            counts["nearest_days"] = (days if counts["nearest_days"] is None
                                     else min(days, counts["nearest_days"]))
            if days < 0:
                counts["expired"] += 1
            elif days <= CRITICAL_DAYS:
                counts["critical"] += 1
            elif days <= WARNING_DAYS:
                counts["warning"] += 1
            else:
                counts["healthy"] += 1
            api_days = item.get("daysToExpiry")
            if isinstance(api_days, int) and not isinstance(api_days, bool) and abs(api_days - days) > 2:
                counts["date_mismatch"] += 1
        status = str(item.get("status") or "").lower()
        if any(s in status for s in ("expired", "suspend", "revoked", "failed", "error")):
            counts["bad_status"] += 1
        if item.get("lastSyncError") not in (None, "") or "fail" in str(item.get("syncStatus", "")).lower():
            counts["domain_sync_errors"] += 1
    for item in zones:
        if item.get("lastSyncError") not in (None, "") or any(x in str(item.get("syncStatus", "")).lower() for x in ("fail", "error")):
            counts["zone_sync_errors"] += 1
        if item.get("recordCount") == 0:
            counts["empty_zones"] += 1
    return counts


def evaluate(counts):
    if not counts["domains"] or not counts["zones"]:
        return "critical", "Empty domain or DNS Zone inventory"
    if any(counts[k] for k in ("expired", "critical", "bad_status", "zone_sync_errors", "domain_sync_errors", "date_mismatch")):
        return "critical", "Expiry, domain status, or DNS synchronization requires urgent review"
    if counts["warning"]:
        return "warning", "One or more domains expire within 30 days"
    if counts["unknown"]:
        return "warning", "One or more domains lack a valid expiration field"
    if counts["empty_zones"]:
        return "warning", "One or more DNS Zones contain no records"
    return "ok", "All checked expiry and sync status fields look healthy"


def make_report(counts, level, message):
    lines = [
        "## SEUS domain and DNS health (read-only)", "",
        "| Indicator | Count |", "|---|---:|",
    ]
    for key in ("domains", "zones", "healthy", "warning", "critical", "expired",
                "unknown", "bad_status", "domain_sync_errors", "zone_sync_errors",
                "empty_zones", "date_mismatch"):
        lines.append("| %s | %s |" % (key, counts[key]))
    lines += ["",
        "Nearest observed expiration: **%s days**" % (
            counts["nearest_days"] if counts["nearest_days"] is not None else "unknown"),
        "", "**Result: %s** — %s" % (level.upper(), message),
        "", "No domain identifiers, API tokens, raw responses or record values logged.",
        "No DNS changes, renewals or Orbit production mutations performed."]
    return "\n".join(lines) + "\n"


def main():
    try:
        token = os.getenv("SEUS_API_TOKEN", "").strip()
        domains = items_from(api_get(token, PATHS[0]))
        zones = items_from(api_get(token, PATHS[1]))
        counts = calculate(domains, zones)
        level, message = evaluate(counts)
        report = make_report(counts, level, message)
        print(report)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(report)
        if level == "critical":
            print("::error::SEUS domain/DNS health requires review")
            return 1
        if level == "warning":
            print("::warning::SEUS domain/DNS health warning")
            if counts["warning"] or counts["unknown"]:
                return 1
        return 0
    except ValueError as error:
        safe = str(error)
        print("::error::" + safe)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write("## SEUS monitor error\n\n" + safe + "\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
