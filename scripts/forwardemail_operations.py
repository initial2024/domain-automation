"""Forward Email domain administration: read-only audit and guarded free registration."""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import quote
from scripts.extra_providers import fe_inventory, NoRedirect, report
from scripts.seus_operations import valid_domain

HOST="https://api.forwardemail.net"
# Only the user's reviewed target domains. Extend through reviewed code, not arbitrary input.
ALLOWED={"typical.kk5.uk","upice.wwxx.uk","noviq.wwxx.uk"}

class APIError(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__("Forward Email HTTP %d"%status)

def api(token,method,path,body=None):
    if not token: raise ValueError("Forward Email token missing")
    if method=="POST":
        if path!="/v1/domains" or not isinstance(body,dict) or set(body)!={"domain","plan","catchall"} or body["domain"] not in ALLOWED or body["plan"]!="free" or body["catchall"] is not False:
            raise ValueError("Only allowlisted free registration with catchall disabled is allowed")
    elif method=="GET":
        if body is not None or not re.fullmatch(r"/v1/domains/[a-zA-Z0-9_.%-]+(?:/aliases\?limit=1000&page=[1-9][0-9]*)?",path):
            raise ValueError("Read route not allowed")
    else: raise ValueError("Method not allowed")
    auth="Basic "+base64.b64encode((token+":").encode()).decode()
    headers={"Authorization":auth,"Accept":"application/json","User-Agent":"domain-automation/1.0"}
    data=None
    if body is not None:
        headers["Content-Type"]="application/json"
        data=json.dumps(body,separators=(",",":")).encode()
    req=urllib.request.Request(HOST+path,method=method,data=data,headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as r:
            raw=r.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError("Response too large")
            return json.loads(raw),r.headers
    except urllib.error.HTTPError as e:
        raise APIError(e.code) from None
    except (urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError,UnicodeError):
        raise ValueError("Forward Email request outcome unknown; do not retry writes automatically") from None

def find_domain(rows,domain):
    found=[r for r in rows if str(r.get("name","")).lower().rstrip(".")==domain]
    if len(found)>1: raise ValueError("Duplicate domain inventory")
    return found[0] if found else None

def register(token,domain,mode,confirmation):
    domain=valid_domain(domain)
    if domain not in ALLOWED: raise ValueError("Target is not in reviewed allowlist")
    if mode not in ("plan","apply"): raise ValueError("Invalid mode")
    existing=find_domain(fe_inventory(token),domain)
    if existing is not None:
        print("Already registered; no changes.")
        return
    if mode=="plan":
        print("PLAN: register free domain with catchall=false. No DNS or routing change.")
        return
    if (os.getenv("GITHUB_EVENT_NAME")!="workflow_dispatch"
        or os.getenv("GITHUB_REPOSITORY")!="initial2024/domain-automation"
        or os.getenv("GITHUB_ACTOR")!="initial2024"
        or os.getenv("GITHUB_REF")!="refs/heads/main"
        or os.getenv("FORWARDEMAIL_REGISTRATION_ENABLED")!="YES"
        or confirmation!="REGISTER_FREE:"+domain):
        raise ValueError("Explicit owner confirmation and registration enable switch required")
    api(token,"POST","/v1/domains",{"domain":domain,"plan":"free","catchall":False})
    result=find_domain(fe_inventory(token),domain)
    if not result or result.get("plan")!="free":
        raise ValueError("Free domain registration not verified; do not retry automatically")
    print("Free account registration verified. DNS, forwarding route and Orbit activation remain separate.")

def alias_count(token,ident):
    seen=set()
    expected=None
    for page in range(1,21):
        obj,h=api(token,"GET","/v1/domains/"+quote(ident,safe="")+"/aliases?limit=1000&page="+str(page))
        if not isinstance(obj,list) or any(not isinstance(x,dict) for x in obj):
            raise ValueError("Unexpected alias inventory")
        try: pages=int(h.get("X-Page-Count",""))
        except (ValueError,TypeError): raise ValueError("Alias pagination unknown") from None
        if pages<0 or pages>20 or (expected is not None and expected!=pages):
            raise ValueError("Alias inventory incomplete")
        expected=pages
        for x in obj:
            key=x.get("id")
            if not isinstance(key,str) or key in seen: raise ValueError("Alias ID missing or duplicate")
            seen.add(key)
        if page>=pages:return len(seen)
    raise ValueError("Alias inventory exceeds bound")

def audit(token):
    rows=fe_inventory(token)
    # Pending delegation is deliberately skipped, even for provider API detail/alias reads.
    counts={"domains":len(rows),"pending_targets_skipped":0,"detail_read_ok":0,
            "detail_read_restricted":0,"detail_http_404":0,"detail_shape_error":0,
            "alias_read_ok":0,"alias_read_restricted":0,"alias_http_404":0,
            "other_read_errors":0,"aliases_observed":0}
    for row in rows:
        name=str(row.get("name","")).lower().rstrip(".")
        if name in ALLOWED:
            counts["pending_targets_skipped"]+=1
            continue
        try:
            name=valid_domain(name)
        except ValueError:
            counts["other_read_errors"]+=1
            continue
        try:
            detail,_=api(token,"GET","/v1/domains/"+quote(name,safe=""))
            if not isinstance(detail,dict) or str(detail.get("name","")).lower().rstrip(".")!=name:
                counts["detail_shape_error"]+=1
            else:
                counts["detail_read_ok"]+=1
        except APIError as e:
            key="detail_read_restricted" if e.status in (402,403) else "detail_http_404" if e.status==404 else "other_read_errors"
            counts[key]+=1
        except ValueError:
            counts["other_read_errors"]+=1
        try:
            counts["aliases_observed"]+=alias_count(token,name)
            counts["alias_read_ok"]+=1
        except APIError as e:
            key="alias_read_restricted" if e.status in (402,403) else "alias_http_404" if e.status==404 else "other_read_errors"
            counts[key]+=1
        except ValueError:
            counts["other_read_errors"]+=1
    result=report("Forward Email management capability",counts)
    print(result)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(result)
    failures=sum(counts[k] for k in ("detail_http_404","detail_shape_error","alias_http_404","other_read_errors"))
    if failures or counts["detail_read_restricted"] or counts["alias_read_restricted"]:
        print("::warning::Some management reads were not verified or are restricted")
    return 1 if failures or not counts["detail_read_ok"] else 0

def main():
    try:
        token=os.getenv("FORWARDEMAIL_API_TOKEN","").strip()
        op=os.getenv("FE_OPERATION","audit")
        if op=="audit":return audit(token)
        if op=="register":
            register(token,os.getenv("FE_TARGET",""),os.getenv("FE_MODE","plan"),os.getenv("FE_CONFIRMATION",""))
            return 0
        raise ValueError("Unsupported operation")
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__":sys.exit(main())
