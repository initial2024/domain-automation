#!/usr/bin/env python3
"""One-time unauthenticated SEUS REST endpoint discovery.

Never sends API tokens. GET only, official host only; no redirects followed.
"""
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PATHS = (
    "/api/domains", "/api/domains/list", "/api/v1/domains",
    "/api/v2/domains", "/api/pfs/domains", "/api/pfs/v1/domains",
    "/api/v1/pfs/domains", "/api/dns/zones", "/api/pfs/zones",
    "/api/v1/dns/zones", "/api/v1/zones",
    "/api/docs", "/api/openapi.json", "/openapi.json",
    "/api/swagger.json", "/api/mcp/pfs",
)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def probe(path):
    url = "https://s.eus" + path
    pieces = urlsplit(url)
    assert pieces.scheme == "https" and pieces.netloc == "s.eus"
    req = urllib.request.Request(url, method="GET",
        headers={"Accept": "application/json", "User-Agent": "domain-automation/endpoint-discovery"})
    try:
        with urllib.request.build_opener(NoRedirects).open(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", "").split(";")[0]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", "").split(";")[0]
    except Exception:
        return "network_error", "none"


def main():
    print("Unauthenticated GET probe: no API token, no raw response bodies")
    print("| Official path | HTTP status | Content-Type |")
    print("|---|---|---|")
    rows = []
    for path in PATHS:
        status, content = probe(path)
        row = "| `%s` | %s | %s |" % (path, status, content or "-")
        print(row)
        rows.append(row)
    import os
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## SEUS endpoint discovery (unauthenticated)\n\n"
                + "| Official path | HTTP | Content-Type |\n|---|---|---|\n"
                + "\n".join(rows) + "\n\nNo credentials sent.\n")


if __name__ == "__main__":
    main()
