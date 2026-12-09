#!/usr/bin/env python3
"""Read-only WENTIAN DNS domain inventory and expiry monitor.

Never print credentials, raw server payloads, or domain names in public logs.
No DNS edits or renewal requests are sent by this program.
"""
import datetime as dt
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

URL = "https://dns.wwxx.uk/api/v1/domains"
WARN_DAYS = 30
CRITICAL_DAYS = 7
DATE_FIELDS = (
    "expires_at", "expiresAt", "expiry", "expires", "expire_at",
    "expireAt", "expiration", "expiration_at", "expirationDate",
    "expiration_date", "expiry_date", "expiryDate", "expire_date", "expireDate",
    "valid_until", "validUntil", "renewal_date", "renewalDate",
    "expire_time", "expiration_time", "expires_on", "expiry_on", "end_date",
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(token):
    if not token or not token.strip():
        raise ValueError("WENTIAN_API_TOKEN is not configured")
    request = Request(URL, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "domain-automation/1.0 (read-only monitor)",
    }, method="GET")
    opener = build_opener(NoRedirect)
    for attempt in range(3):
        try:
            with opener.open(request, timeout=20) as response:
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError("WENTIAN API response exceeds size limit")
                return json.loads(raw.decode("utf-8-sig"))
        except HTTPError as error:
            if error.code in (401, 403):
                raise ValueError("WENTIAN API authentication rejected (HTTP %d)" % error.code) from None
            if error.code in (301, 302, 303, 307, 308):
                raise ValueError("Unexpected HTTP redirect; refusing to forward API credentials") from None
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise ValueError("WENTIAN API returned HTTP %d" % error.code) from None
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise ValueError("Network connection to WENTIAN API failed") from None
        except (json.JSONDecodeError, UnicodeError):
            raise ValueError("WENTIAN API did not return valid JSON") from None
        time.sleep(2 * (attempt + 1))
    raise ValueError("WENTIAN API unavailable")


def extract_items(payload):
    """Handle common read-only inventory response wrappers, fail closed otherwise."""
    current = payload
    for _ in range(5):
        if isinstance(current, list):
            return current
        if not isinstance(current, dict):
            break
        if current.get("success") is False or current.get("ok") is False:
            raise ValueError("WENTIAN API reports request failure")
        found = False
        for key in ("domains", "items", "list", "results", "data", "result"):
            value = current.get(key)
            if isinstance(value, (list, dict)):
                current, found = value, True
                break
        if not found:
            break
    raise ValueError("Unrecognized domain-list response schema; no renewal attempted")


def parse_date(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        value = value / 1000 if value > 10**11 else value
        if not 946684800 <= value <= 4102444800:
            return None
        return dt.datetime.fromtimestamp(value, dt.timezone.utc).date()
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if value.isdecimal():
        return parse_date(int(value))
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def inspect(payload, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    items = extract_items(payload)
    counts = {"total": len(items), "healthy": 0, "warning": 0,
              "critical": 0, "expired": 0, "unknown": 0}
    nearest = None
    for item in items:
        if not isinstance(item, dict):
            counts["unknown"] += 1
            continue
        expiry = next((date for key in DATE_FIELDS if (date := parse_date(item.get(key))) is not None), None)
        if expiry is None:
            counts["unknown"] += 1
            continue
        days = (expiry - today).days
        nearest = min(nearest, days) if nearest is not None else days
        if days < 0:
            counts["expired"] += 1
        elif days <= CRITICAL_DAYS:
            counts["critical"] += 1
        elif days <= WARN_DAYS:
            counts["warning"] += 1
        else:
            counts["healthy"] += 1
    counts["nearest_days"] = nearest
    return counts


def summary(counts, issue=None):
    rows = [
        "## WENTIAN domain monitoring (read-only)",
        "",
        "| Check | Count |", "|---|---:|",
    ]
    for key in ("total", "healthy", "warning", "critical", "expired", "unknown"):
        rows.append("| %s | %s |" % (key, counts.get(key, 0)))
    nearest = counts.get("nearest_days")
    rows += ["", "Earliest known expiry: **%s days**" % (nearest if nearest is not None else "unknown"),
             "", "This workflow never renews domains or edits DNS records.",
             "Domain names and API responses are deliberately omitted from public logs."]
    if counts.get("unknown"):
        rows.append("\nSome domain records have no recognized expiry field; expiry monitoring is incomplete.")
    if issue:
        rows.append("\n**Attention:** %s" % issue)
    return "\n".join(rows) + "\n"


def main():
    try:
        counts = inspect(fetch(os.getenv("WENTIAN_API_TOKEN", "")))
        issue = None
        if counts["expired"] or counts["critical"]:
            issue = "Expired or <=7-day domain detected. Review WENTIAN dashboard now."
        elif counts["warning"]:
            issue = "Domain expiring within 30 days; inspect WENTIAN dashboard."
        elif counts["unknown"]:
            issue = "Expiry field missing or unrecognized; verify dates manually."
        if not counts["total"]:
            issue = "WENTIAN API returned zero domains; verify the account and permissions."
        report = summary(counts, issue)
        print(report)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
                output.write(report)
        if counts["expired"] or counts["critical"] or counts["warning"] or not counts["total"]:
            print("::error::WENTIAN domain monitor requires review")
            return 1
        if counts["unknown"]:
            print("::error::Expiry data unavailable for one or more domains")
            return 1
        return 0
    except ValueError as error:
        message = str(error)
        print("::error::%s" % message)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
                output.write("## WENTIAN monitor error\n\n" + message + "\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
