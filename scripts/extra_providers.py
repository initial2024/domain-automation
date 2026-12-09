#!/usr/bin/env python3
"""Read-only Forward Email and Transfur monitors; public-safe aggregate output."""
import base64
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

FE="https://api.forwardemail.net"
TF="https://api.pet"
LIMIT=2_000_000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def read(provider,path,token):
    if not token or not token.strip():
        raise ValueError("API token missing")
    if provider=="forwardemail" and path.startswith("/v1/domains?"):
        host=FE
        auth="Basic "+base64.b64encode((token+":").encode()).decode()
    elif provider=="transfur" and path in ("/v1/domains","/v1/openapi.json"):
        host=TF
        auth="Bearer "+token
    else:
        raise ValueError("Endpoint not allowed")
    req=urllib.request.Request(host+path,method="GET",headers={
        "Authorization":auth,"Accept":"application/json","User-Agent":"domain-automation/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as response:
            raw=response.read(LIMIT+1)
            if len(raw)>LIMIT:
                raise ValueError("Response exceeds size limit")
            return json.loads(raw),response.headers
    except urllib.error.HTTPError as e:
        raise ValueError("API HTTP %d"%e.code) from None
    except (urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError,UnicodeError):
        raise ValueError("API network or JSON failure") from None

def checked_rows(value):
    if not isinstance(value,list) or any(not isinstance(i,dict) for i in value):
        raise ValueError("Unexpected inventory schema")
    return value

def fe_inventory(token):
    out=[]
    seen=set()
    expected_pages=None
    for page in range(1,21):
        rows,headers=read("forwardemail","/v1/domains?limit=1000&page=%d"%page,token)
        rows=checked_rows(rows)
        try:
            pages=int(headers.get("X-Page-Count",""))
            current=int(headers.get("X-Page-Current",str(page)))
        except (ValueError,TypeError):
            raise ValueError("Missing or invalid pagination metadata") from None
        if not 0<=pages<=20 or current!=page or (expected_pages is not None and pages!=expected_pages):
            raise ValueError("Inventory pagination changed or exceeded bound")
        expected_pages=pages
        for row in rows:
            ident=row.get("id")
            if not isinstance(ident,str) or not ident or ident in seen:
                raise ValueError("Missing or duplicate domain identifier")
            seen.add(ident)
            out.append(row)
        if page>=pages:
            n=headers.get("X-Item-Count")
            if n is not None:
                try: total=int(n)
                except ValueError: raise ValueError("Invalid inventory count") from None
                if total!=len(out): raise ValueError("Incomplete inventory")
            return out
    raise ValueError("Pagination limit exceeded")

def fe_counts(rows):
    result={"domains":len(rows),"both_verified":0,"mx_unverified":0,"txt_unverified":0,"unknown":0}
    for row in rows:
        mx,txt=row.get("has_mx_record"),row.get("has_txt_record")
        if type(mx) is not bool or type(txt) is not bool:
            result["unknown"]+=1
        if mx is False: result["mx_unverified"]+=1
        if txt is False: result["txt_unverified"]+=1
        if mx is True and txt is True: result["both_verified"]+=1
    return result

def tf_inventory(token):
    obj,headers=read("transfur","/v1/domains",token)
    if isinstance(obj,list):
        return checked_rows(obj)
    if not isinstance(obj,dict) or obj.get("success") is False or obj.get("ok") is False:
        raise ValueError("Unexpected Transfur response")
    rows=next((obj[k] for k in ("domains","items","data","results") if isinstance(obj.get(k),list)),None)
    rows=checked_rows(rows)
    if any(obj.get(k) for k in ("next","next_cursor","has_more","pagination")):
        raise ValueError("Pagination not verified")
    if "total" in obj and (type(obj["total"]) is not int or obj["total"]!=len(rows)):
        raise ValueError("Incomplete inventory")
    return rows

def expiry_date(raw):
    if not isinstance(raw,str): return None
    try:
        value=dt.datetime.fromisoformat(raw.replace("Z","+00:00"))
        if value.tzinfo is not None: value=value.astimezone(dt.timezone.utc)
        return value.date()
    except ValueError:
        return None

def tf_counts(rows,today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    result={"domains":len(rows),"permanent":0,"healthy":0,"warning":0,"critical":0,"expired":0,"unknown":0,"nearest_days":None}
    for row in rows:
        permanent=row.get("is_permanent")
        if type(permanent) is not bool:
            result["unknown"]+=1
            continue
        if permanent:
            result["permanent"]+=1
            continue
        expiry=expiry_date(row.get("expires_at"))
        if expiry is None:
            result["unknown"]+=1
            continue
        days=(expiry-today).days
        nearest=result["nearest_days"]
        result["nearest_days"]=days if nearest is None else min(nearest,days)
        key="expired" if days<0 else "critical" if days<=7 else "warning" if days<=30 else "healthy"
        result[key]+=1
    return result

def report(provider,counts):
    lines=["## "+provider+" read-only monitor","","| Indicator | Value |","|---|---:|"]
    lines.extend("| %s | %s |"%(k,"n/a" if v is None else v) for k,v in counts.items())
    lines+=["","No names, credentials, raw API bodies, or DNS content logged.","No renewal, permanent conversion, DNS changes, alias changes, or Orbit writes performed."]
    return "\n".join(lines)+"\n"

def main():
    provider=sys.argv[1] if len(sys.argv)==2 else ""
    try:
        if provider=="forwardemail":
            counts=fe_counts(fe_inventory(os.environ.get("FORWARDEMAIL_API_TOKEN","")))
            alert=any(counts[k] for k in ("mx_unverified","txt_unverified","unknown")) or not counts["domains"]
        elif provider=="transfur":
            counts=tf_counts(tf_inventory(os.environ.get("TRANSFUR_API_TOKEN","")))
            alert=any(counts[k] for k in ("warning","critical","expired","unknown")) or not counts["domains"]
        else: raise ValueError("Unsupported monitor")
        output=report(provider,counts)
        print(output)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f: f.write(output)
        # Forward Email flags may include an intentionally unfinished domain. Report an honest
        # warning with successful connectivity; Transfur expiry warnings require action.
        if alert:
            print("::warning::Provider inventory requires review")
            return 1 if provider=="transfur" or not counts["domains"] or counts["unknown"] else 0
        return 0
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__":
    sys.exit(main())
