#!/usr/bin/env python3
"""SEUS REST read-only integration (provider endpoint must be explicitly verified).

No renewal/DNS/SSL write operations are implemented.
The API token is never sent to MCP's OAuth-only endpoint.
"""
import json
import os
import sys
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def require_verified_endpoint(url):
    value = urlsplit((url or "").strip())
    if (value.scheme != "https" or value.netloc != "s.eus"
            or not value.path.startswith("/api/") or
            value.path.startswith("/api/mcp") or
            value.path.startswith("/api/oauth") or
            value.username or value.password or value.port or value.query or value.fragment):
        raise ValueError("SEUS_DOMAINS_READ_URL is missing or not a permitted verified SEUS REST endpoint")
    return value.geturl()


def safe_fetch(token, url):
    if not token or not token.strip():
        raise ValueError("SEUS_API_TOKEN is missing; add it to GitHub Actions repository secrets")
    checked = require_verified_endpoint(url)
    req = Request(checked, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "domain-automation-seus-readonly/1.0",
    }, method="GET")
    try:
        with build_opener(NoRedirects).open(req, timeout=20) as response:
            body = response.read(1000001)
            if len(body) > 1000000:
                raise ValueError("SEUS REST response was too large")
            payload = json.loads(body.decode("utf-8"))
    except HTTPError as exc:
        raise ValueError("SEUS REST endpoint returned HTTP %d (check API docs/scopes)" % exc.code) from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("SEUS REST endpoint unreachable") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("SEUS REST endpoint returned non-JSON data") from None
    return payload


def count_domains(payload):
    data = payload
    for _ in range(5):
        if isinstance(data, list):
            return len(data)
        if not isinstance(data, dict):
            break
        if data.get("success") is False or data.get("ok") is False:
            raise ValueError("SEUS API returned an error response")
        for key in ("domains", "items", "list", "results", "data", "result"):
            next_data = data.get(key)
            if isinstance(next_data, (dict, list)):
                data = next_data
                break
        else:
            break
    raise ValueError("Unrecognized SEUS domain list response; review schema before enabling schedule")


def main():
    try:
        token = os.environ.get("SEUS_API_TOKEN", "")
        url = os.environ.get("SEUS_DOMAINS_READ_URL", "")
        payload = safe_fetch(token, url)
        total = count_domains(payload)
        msg = "SEUS REST read-only check passed: %d domain records. No write operations performed." % total
        print(msg)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write("## SEUS REST read-only integration\n\n" + msg + "\n")
        return 0
    except ValueError as exc:
        print("::error::" + str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
