#!/usr/bin/env python3
"""Read-only, credentialed SEUS REST capability probe.

No write operation. No redirects. No raw response or domain names in logs.
"""
import json
import os
import sys
import urllib.error
import urllib.request

HOST = "https://s.eus"
CANDIDATES = (
    "/api/domains",
    "/api/domains/list",
    "/api/dns/zones",
)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def classify_payload(value):
    if isinstance(value, list):
        return "list", len(value)
    if isinstance(value, dict):
        names = sorted(str(x) for x in value.keys() if isinstance(x, str))
        safe_keys = ",".join(x for x in names if x not in ("token", "secret", "password", "credential", "key"))[:120]
        for key in ("domains", "items", "results", "data", "result", "zones"):
            child = value.get(key)
            if isinstance(child, list):
                return "object:" + safe_keys, len(child)
            if isinstance(child, dict):
                for k in ("domains", "items", "zones", "list"):
                    nested = child.get(k)
                    if isinstance(nested, list):
                        return "object:" + safe_keys, len(nested)
        return "object:" + safe_keys, None
    return type(value).__name__, None


def probe(token, path):
    assert path in CANDIDATES and path.startswith("/")
    request = urllib.request.Request(
        HOST + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "User-Agent": "domain-automation/read-only-capability-probe",
        },
        method="GET",
    )
    try:
        with urllib.request.build_opener(NoRedirects).open(request, timeout=20) as resp:
            data = resp.read(1000001)
            if len(data) > 1000000:
                return "over_1MB", "", None
            if "json" not in resp.headers.get("Content-Type", "").lower():
                return resp.status, "non-json", None
            try:
                kind, count = classify_payload(json.loads(data.decode("utf-8")))
            except (ValueError, UnicodeError):
                kind, count = "invalid-json", None
            return resp.status, kind, count
    except urllib.error.HTTPError as err:
        # Never read or print authentication error bodies.
        return err.code, "", None
    except (urllib.error.URLError, TimeoutError, OSError):
        return "network_error", "", None


def main():
    token = os.getenv("SEUS_API_TOKEN", "").strip()
    if not token:
        print("::error::SEUS_API_TOKEN not configured")
        return 2
    lines = ["## SEUS authenticated GET-only API probe", "",
             "| Path | HTTP | Response shape | List count |",
             "|---|---|---|---|"]
    usable = False
    for path in CANDIDATES:
        status, kind, count = probe(token, path)
        if status == 200 and "invalid" not in kind:
            usable = True
        lines.append("| `%s` | %s | %s | %s |" %
                     (path, status, kind.replace("|", "/"), "-" if count is None else count))
    lines += ["", "All calls: GET only to https://s.eus. No redirects followed.",
              "No DNS edits, renewal, Orbit production changes, raw responses, or token values logged."]
    report = "\n".join(lines) + "\n"
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report)
    if not usable:
        print("::warning::No verified SEUS REST domain listing endpoint")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
