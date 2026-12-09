#!/usr/bin/env python3
"""Audit public SEUS OpenAPI metadata (never prints auth-bearing data)."""
import json
import os
import urllib.request
import urllib.error
from urllib.parse import urlsplit

URL = "https://s.eus/api/openapi.json"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch():
    req = urllib.request.Request(URL, method="GET",
        headers={"Accept": "application/json", "User-Agent": "domain-automation-openapi-review/1.0"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
        raw = r.read(5000001)
        if len(raw) > 5000000:
            raise ValueError("OpenAPI metadata too large")
        return json.loads(raw.decode("utf-8"))


def audit(obj):
    print("OpenAPI version:", obj.get("openapi", obj.get("swagger", "?")))
    info = obj.get("info") or {}
    print("API title:", str(info.get("title", "?"))[:120])
    paths = obj.get("paths", {})
    print("Total documented paths:", len(paths))
    print("| Operation | Path | Operation ID | Summary | Params |")
    print("|---|---|---|---|---|")
    rows = []
    for path, spec in sorted(paths.items()):
        if not isinstance(spec, dict) or not any(x in path.lower() for x in ("domain", "dns", "zone", "renew", "record", "extension", "expiry")):
            continue
        for verb in ("get", "post", "put", "patch", "delete"):
            op = spec.get(verb)
            if not isinstance(op, dict):
                continue
            summary = str(op.get("summary", "")).replace("|", "/").replace("\n", " ")[:130]
            op_id = str(op.get("operationId", "")).replace("|", "")[:90]
            params = ",".join(str(p.get("name", "")) for p in op.get("parameters", []) if isinstance(p, dict))[:120]
            row = "| %s | `%s` | %s | %s | %s |" % (verb.upper(), path, op_id, summary, params)
            rows.append(row)
            print(row)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## SEUS official OpenAPI API routes\n\n| Operation | Path | Operation ID | Summary | Params |\n|---|---|---|---|---|\n"
                    + "\n".join(rows) + "\n\nNo token sent. No API writes performed.\n")
    return len(rows)


if __name__ == "__main__":
    count = audit(fetch())
    if not count:
        raise SystemExit("No domain or DNS operations in SEUS OpenAPI")
