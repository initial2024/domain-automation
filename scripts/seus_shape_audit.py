#!/usr/bin/env python3
"""SEUS authenticated GET metadata shape audit. Never logs domains or secrets."""
import os
import json
from scripts.seus_auth_probe import NoRedirects, HOST, CANDIDATES
from urllib.request import Request, build_opener


def inspect(path, token):
    req=Request(HOST+path,method="GET",headers={"Authorization":"Bearer "+token,"Accept":"application/json","User-Agent":"domain-automation/read-only-capability-probe"})
    with build_opener(NoRedirects).open(req,timeout=20) as r:
        data=r.read(1000001)
        if len(data)>1000000: raise ValueError("response too large")
        obj=json.loads(data.decode("utf-8"))
    if not isinstance(obj,dict): raise ValueError("expected object")
    items=obj.get("items")
    if not isinstance(items,list): raise ValueError("expected items list")
    print("endpoint:",path)
    print("record count:",len(items))
    print("record field types:")
    for field in sorted({field for item in items if isinstance(item,dict) for field in item.keys()}):
        types=sorted({type(item[field]).__name__ for item in items if isinstance(item,dict) and field in item})
        # Log field names and types ONLY; never values.
        print("  %s: %s"%(field[:80], ",".join(types)))
    for field in ("expires_at","expiresAt","expiry","expiration","expire_at","expire_time","expires_on","expiration_date","renewal_date","is_expired","status"):
        if items and any(field in item for item in items if isinstance(item,dict)):
            print("expiry candidate field present:",field)


def main():
    token=os.getenv("SEUS_API_TOKEN","")
    if not token: raise ValueError("secret missing")
    for path in ("/api/domains","/api/dns/zones"):
        inspect(path,token)

if __name__=="__main__":
    main()
