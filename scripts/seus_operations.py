#!/usr/bin/env python3
"""Guarded SEUS DNS MX and domain renewal operations.

READ-ONLY by default. Only authorized manual workflow_dispatch can write.
No writes are performed by scheduled tasks. No raw API responses or secrets logged.
Write request bodies require production validation; never assume a 2xx confirms outcome.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import quote
from scripts.operation_policy import require_unheld, require_owner_dispatch

HOST="https://s.eus"
MX_TARGETS=("mx1.forwardemail.net", "mx2.forwardemail.net")
RENEW_WINDOW_DAYS=30


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def valid_domain(raw):
    if not isinstance(raw,str):
        raise ValueError("Target domain missing")
    name=raw.strip().lower().rstrip(".")
    if len(name)>253 or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",name):
        raise ValueError("Target must be an exact DNS domain name")
    if any(x.startswith("-") or x.endswith("-") or len(x)>63 for x in name.split(".")):
        raise ValueError("Invalid DNS domain label")
    return name


def request(token, method, path, body=None):
    if not token:
        raise ValueError("SEUS_API_TOKEN is missing")
    if method not in ("GET","POST"):
        raise ValueError("Only verified GET and guarded POST operations are allowed")
    # All dynamic IDs come from authenticated, verified list results; URL encode each ID.
    if not path.startswith(("/api/domains", "/api/dns/zones")) or "//" in path:
        raise ValueError("Unexpected SEUS API path")
    data=json.dumps(body,separators=(",",":")).encode() if body is not None else None
    headers={"Authorization":"Bearer "+token,"Accept":"application/json",
             "User-Agent":"domain-automation/read-only-capability-probe"}
    if data is not None:
        headers["Content-Type"]="application/json"
    req=urllib.request.Request(HOST+path,method=method,data=data,headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as response:
            raw=response.read(1000001)
            if len(raw)>1000000:
                raise ValueError("SEUS API response too large")
            if not raw:
                return None
            if "json" not in response.headers.get("Content-Type","").lower():
                raise ValueError("SEUS API returned non-JSON data")
            try:
                return json.loads(raw.decode("utf-8"))
            except (json.JSONDecodeError,UnicodeError):
                raise ValueError("SEUS API returned invalid JSON") from None
    except urllib.error.HTTPError as e:
        # Do not print full error bodies: these could include credentials or record contents.
        raise ValueError("SEUS API returned HTTP %d during %s" % (e.code,method)) from None
    except (urllib.error.URLError,TimeoutError,OSError):
        raise ValueError("SEUS API network failure during "+method) from None


def inventory(token,path):
    result=request(token,"GET",path)
    if not isinstance(result,dict) or not isinstance(result.get("items"),list):
        raise ValueError("Unexpected inventory response")
    items=result["items"]
    if any(not isinstance(i,dict) for i in items):
        raise ValueError("Invalid inventory item")
    if result.get("total",len(items))!=len(items):
        raise ValueError("Inventory pagination requires review")
    return items


def find_exact(items,name):
    found=[i for i in items if str(i.get("fqdn","")).strip().rstrip(".").lower()==name]
    if len(found)!=1:
        raise ValueError("Target domain/Zone not found uniquely in SEUS account")
    ident=found[0].get("id")
    if not isinstance(ident,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,200}",ident):
        raise ValueError("Unexpected resource ID")
    return found[0],quote(ident,safe="")


def read_zone(token,name):
    zone,zid=find_exact(inventory(token,"/api/dns/zones"),name)
    data=request(token,"GET","/api/dns/zones/"+zid)
    if not isinstance(data,dict) or not isinstance(data.get("records"),list):
        raise ValueError("Unexpected DNS Zone detail shape")
    if any(not isinstance(row,dict) for row in data["records"]):
        raise ValueError("Invalid DNS record")
    return zid,data["records"]


def parse_mx_record(row):
    raw=str(row.get("content","")).strip().lower()
    match=re.fullmatch(r"(\d{1,5})\s+(\S+)",raw)
    if match:
        prefix=int(match.group(1))
        field=row.get("priority")
        return match.group(2).rstrip("."),prefix,(field is None or field==prefix)
    return raw.rstrip("."),row.get("priority"),True


def mx_plan(records,zone_name):
    roots={"@", "", zone_name, zone_name+"."}
    present={}
    conflicts=0
    for row in records:
        if str(row.get("type","")).upper()!="MX" or str(row.get("name","")).lower() not in roots:
            continue
        target,priority,consistent=parse_mx_record(row)
        if row.get("disabled") is True or target not in MX_TARGETS or type(priority) is not int or priority!=0 or not consistent or target in present:
            conflicts+=1
        else:
            present[target]=True
    missing=[target for target in MX_TARGETS if target not in present]
    return {"existing":len(present),"missing":missing,"conflicts":conflicts}


def expiry_days(value,today=None):
    if not isinstance(value,str) or len(value)<10:
        raise ValueError("Unrecognized domain expiration field")
    try:
        end=dt.date.fromisoformat(value[:10])
    except ValueError:
        raise ValueError("Invalid expiration date") from None
    today=today or dt.datetime.now(dt.timezone.utc).date()
    return (end-today).days


def ensure_guard(operation,domain,confirmation):
    require_unheld(domain)
    require_owner_dispatch()
    if os.getenv("SEUS_PRODUCTION_WRITES_ENABLED")!="YES":
        raise ValueError("Production writes disabled: set SEUS_PRODUCTION_WRITES_ENABLED=YES only after review")
    expected="APPLY:"+operation+":"+domain
    if confirmation!=expected:
        raise ValueError("Explicit confirmation must match: "+expected)
    if operation=="renew" and os.getenv("SEUS_RENEW_WRITES_ENABLED")!="YES":
        raise ValueError("Domain renewal remains disabled pending provider billing/request-body review")


def ensure_mx(token,domain,apply,confirmation):
    zid,rows=read_zone(token,domain)
    plan=mx_plan(rows,domain)
    print("Forward Email MX plan: present=%d, missing=%d, conflicts=%d" %
          (plan["existing"],len(plan["missing"]),plan["conflicts"]))
    if plan["conflicts"]:
        raise ValueError("Conflicting root MX records exist; refusing to overwrite mail routing")
    if not apply:
        print("DRY RUN — no DNS records modified")
        return
    ensure_guard("mx",domain,confirmation)
    for host in plan["missing"]:
        # Recheck immediately before each write; concurrent or partial changes fail closed.
        current_id,current_rows=read_zone(token,domain)
        current=mx_plan(current_rows,domain)
        if current_id!=zid or current["conflicts"]:
            raise ValueError("DNS changed before write; stop for review")
        if host not in current["missing"]:
            continue
        # One operation at a time, no blind retries or deletion of existing records.
        request(token,"POST","/api/dns/zones/"+zid+"/records",
                {"name":"@","type":"MX","content":"0 "+host,"priority":0,"ttl":3600})
        latest_id,latest=read_zone(token,domain)
        verified=mx_plan(latest,domain)
        if latest_id!=zid or verified["conflicts"] or host in verified["missing"]:
            raise ValueError("MX write not verified; stop and inspect DNS manually before retrying")
        print("One new MX record verified")
    print("Forward Email MX action completed; authoritative resolution still requires checking")


def renew(token,domain,apply,confirmation):
    record,ident=find_exact(inventory(token,"/api/domains"),domain)
    days=expiry_days(record.get("expiresAt"))
    print("Domain renewal preflight: %d days to expiry" % days)
    if days>RENEW_WINDOW_DAYS or days<0:
        if not apply:
            print("NOT_DUE under the 0–30-day review window; no renewal request sent")
            return
        raise ValueError("Renewal outside current 0–30-day safety window")
    if not apply:
        print("DRY RUN — no renewal request sent")
        return
    ensure_guard("renew",domain,confirmation)
    latest,latest_id=find_exact(inventory(token,"/api/domains"),domain)
    old=record.get("expiresAt")
    if latest_id!=ident or latest.get("expiresAt")!=old or str(latest.get("status","")).lower()!="active":
        raise ValueError("Domain state or expiration changed; stop for review")
    claimed=latest.get("daysToExpiry")
    if type(claimed) is not int or abs(claimed-days)>2:
        raise ValueError("Provider expiration metadata disagrees; stop for review")
    # Renewal cost and payload semantics must be verified before SEUS_RENEW_WRITES_ENABLED is enabled.
    request(token,"POST","/api/domains/"+ident+"/renew",{})
    new_record,new_id=find_exact(inventory(token,"/api/domains"),domain)
    if new_id!=ident or expiry_days(new_record.get("expiresAt"))<=expiry_days(old):
        raise ValueError("Renewal response uncertain; DO NOT retry automatically; inspect provider console")
    print("Renewal confirmed by later expiration date")


def main():
    try:
        domain=valid_domain(os.getenv("SEUS_TARGET_DOMAIN",""))
        operation=os.getenv("SEUS_OPERATION","")
        mode=os.getenv("SEUS_MODE","plan")
        if operation not in ("mx","renew") or mode not in ("plan","apply"):
            raise ValueError("Unsupported operation or mode")
        token=os.getenv("SEUS_API_TOKEN","").strip()
        confirmation=os.getenv("SEUS_CONFIRMATION","")
        if operation=="mx":
            ensure_mx(token,domain,mode=="apply",confirmation)
        else:
            renew(token,domain,mode=="apply",confirmation)
        return 0
    except ValueError as error:
        print("::error::"+str(error))
        return 1


if __name__=="__main__":
    sys.exit(main())
