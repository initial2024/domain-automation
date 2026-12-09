#!/usr/bin/env python3
"""Read-only SEUS capability inspection using HTTP OPTIONS and GET.

Never sends POST, PUT, PATCH or DELETE. Never logs domain or record identifiers.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import quote


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call(token, path, method="GET"):
    req=urllib.request.Request("https://s.eus" + path,method=method,
      headers={"Authorization":"Bearer "+token,"Accept":"application/json",
               "User-Agent":"domain-automation/read-only-capability-probe"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as r:
            data=r.read(1000001) if method=="GET" else b""
            if len(data)>1000000: return "oversize", "-", None
            obj=json.loads(data.decode("utf-8")) if data else None
            return r.status, r.headers.get("Allow","-"), obj
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Allow","-"), None
    except (urllib.error.URLError, TimeoutError, OSError):
        return "network-error", "-", None


def main():
    token=os.getenv("SEUS_API_TOKEN","")
    if not token: raise SystemExit("Missing SEUS_API_TOKEN")
    status, _, z=call(token,"/api/dns/zones")
    if status != 200 or not isinstance(z,dict) or not z.get("items"):
        raise SystemExit("DNS Zone list inaccessible")
    zone=z["items"][0]
    zid=quote(str(zone["id"]),safe="")
    s,_,detail=call(token,"/api/dns/zones/"+zid)
    if s!=200 or not isinstance(detail,dict):
        raise SystemExit("DNS Zone details inaccessible")
    records=detail.get("records",[])
    s, _, d=call(token,"/api/domains")
    if s!=200 or not isinstance(d,dict):
        raise SystemExit("Domain list inaccessible")
    domains=d.get("items",[])
    checks=[
        ("DNS record collection","/api/dns/zones/"+zid+"/records"),
        ("DNS Zone details","/api/dns/zones/"+zid),
    ]
    if records:
        rid=records[0].get("id")
        if isinstance(rid,str) and len(rid)<=200:
            checks.append(("DNS single record","/api/dns/zones/"+zid+"/records/"+quote(rid,safe="")))
    if domains:
        did=domains[0].get("id")
        if isinstance(did,str) and len(did)<=200:
            did=quote(did,safe="")
            checks.extend([("Domain detail","/api/domains/"+did),
                           ("Domain renewal","/api/domains/"+did+"/renew")])
    lines=["## SEUS REST method availability (HTTP OPTIONS only)","",
        "| Resource | HTTP OPTIONS | Allow header |","|---|---|---|"]
    for label,path in checks:
        code, allow, _=call(token,path,method="OPTIONS")
        lines.append("| %s | %s | %s |"%(label,code,allow.replace("|","/")))
    lines+=["","Read-only OPTIONS; no resources changed, no IDs or credentials logged."]
    report="\n".join(lines)+"\n"
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(report)

if __name__=="__main__":
    main()
