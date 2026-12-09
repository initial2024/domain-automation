#!/usr/bin/env python3
"""Probe a small set of safe SEUS DNS GET routes (not write routes).

Uses one zone from the authenticated listing. Prints no zone IDs, domain names,
record names/contents, or response payloads. Refuses redirects.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import quote


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(token, path):
    assert path.startswith("/api/dns/") and not path.startswith("//")
    req = urllib.request.Request("https://s.eus" + path, method="GET",
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/json",
                 "User-Agent": "domain-automation/read-only-capability-probe"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
            data = r.read(1000001)
            if len(data) > 1000000:
                return "oversize", None
            if "json" not in r.headers.get("Content-Type", ""):
                return "non-json", None
            return r.status, json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, TimeoutError, OSError):
        return "network-error", None


def inspect_record_fields(obj):
    records = obj.get("records") if isinstance(obj, dict) else None
    if not isinstance(records, list):
        return []
    fields = sorted({k for row in records if isinstance(row, dict) for k in row.keys()})
    return [(name, ",".join(sorted({type(row[name]).__name__ for row in records if isinstance(row, dict) and name in row}))) for name in fields]


def options_allow(token, path):
    req = urllib.request.Request("https://s.eus" + path, method="OPTIONS",
        headers={"Authorization": "Bearer " + token,
                 "User-Agent": "domain-automation/read-only-capability-probe"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=10) as r:
            return r.status, r.headers.get("Allow", "-")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Allow", "-")
    except (urllib.error.URLError, TimeoutError, OSError):
        return "network-error", "-"


def describe(obj):
    if isinstance(obj, list):
        return "list (%d)" % len(obj)
    if isinstance(obj, dict):
        parts = []
        for key in ("items", "records", "data", "result"):
            if isinstance(obj.get(key), list):
                parts.append("%s-list(%d)" % (key, len(obj[key])))
            elif isinstance(obj.get(key), dict):
                parts.append("%s-object" % key)
        return "object" + (" " + " ".join(parts) if parts else "")
    return type(obj).__name__


def main():
    token = os.getenv("SEUS_API_TOKEN", "").strip()
    if not token:
        print("::error::SEUS_API_TOKEN not set")
        return 1
    status, body = fetch(token, "/api/dns/zones")
    if status != 200 or not isinstance(body, dict) or not isinstance(body.get("items"), list):
        print("::error::Zone inventory unavailable")
        return 2
    zones = body["items"]
    if not zones:
        print("::error::No DNS zones")
        return 2
    zid = zones[0].get("id")
    if not isinstance(zid, str) or not 1 <= len(zid) <= 200:
        print("::error::Zone ID format unsupported")
        return 2
    safe_id = quote(zid, safe="")
    paths = (
        ("GET /api/dns/zones/{id}/records", "/api/dns/zones/" + safe_id + "/records"),
        ("GET /api/dns/zones/{id}", "/api/dns/zones/" + safe_id),
        ("GET /api/dns/records", "/api/dns/records"),
        ("GET /api/dns/records?zoneId={id}", "/api/dns/records?zoneId=" + safe_id),
    )
    lines = ["## SEUS DNS read-only route capability audit", "",
             "| Candidate | HTTP | Response type |", "|---|---|---|"]
    for label, path in paths:
        code, result = fetch(token, path)
        lines.append("| %s | %s | %s |" % (label, code, describe(result)))
    detail_code, detail = fetch(token, "/api/dns/zones/" + safe_id)
    if detail_code == 200:
        lines += ["", "### Record field names and types (no values)", "", "| Field | Type |", "|---|---|"]
        for name, kind in inspect_record_fields(detail):
            lines.append("| %s | %s |" % (name.replace("|", ""), kind))
    lines += ["", "### Non-mutating HTTP OPTIONS capability", "", "| Path | HTTP | Allow |", "|---|---|---|"]
    for label, path in (("zone", "/api/dns/zones/" + safe_id),
                        ("zone-records", "/api/dns/zones/" + safe_id + "/records")):
        code, allow = options_allow(token, path)
        lines.append("| %s | %s | %s |" % (label, code, allow.replace("|", "/")[:120]))
    lines += ["", "GET and OPTIONS only. Zone IDs, domain names, record contents and API keys are not logged."]
    report = "\n".join(lines) + "\n"
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
