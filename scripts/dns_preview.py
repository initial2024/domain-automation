"""Generic read-only DNS plan for ordinary public address/CNAME records.

Never accepts a write mode, never prints DNS record values or resource IDs.
TXT/MX/NS are intentionally excluded from this generic planner.
"""
import ipaddress
import os
import re
import sys
from scripts.seus_operations import valid_domain,read_zone
from scripts.operation_policy import DELEGATION_HOLD

def owner_name(value,zone):
    name=str(value).strip().lower().rstrip(".")
    if name in ("","@",zone): return zone
    if name.endswith("."+zone): return valid_domain(name)
    if "." in name:
        # Relative multi-label owner names are ambiguous; supply an FQDN.
        raise ValueError("Use a single relative label or an FQDN within the Zone")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",name):
        raise ValueError("Invalid record owner")
    return valid_domain(name+"."+zone)

def record_value(kind,value):
    value=str(value).strip()
    if kind in ("A","AAAA"):
        try: address=ipaddress.ip_address(value)
        except ValueError: raise ValueError("Invalid IP record value") from None
        if address.version!=(4 if kind=="A" else 6):
            raise ValueError("IP address family does not match record type")
        return str(address)
    if kind=="CNAME":return valid_domain(value)
    raise ValueError("Unsupported record type; use A, AAAA or CNAME")

def preview(zone,records,operation,kind,name,value=""):
    zone=valid_domain(zone)
    if operation not in ("create","update","delete") or kind not in ("A","AAAA","CNAME"):
        raise ValueError("Unsupported operation or type")
    owner=owner_name(name,zone)
    if kind=="CNAME" and owner==zone:
        raise ValueError("Apex CNAME is not supported by this generic planner")
    desired=record_value(kind,value) if operation!="delete" else None
    if operation=="delete" and value.strip():
        raise ValueError("Leave record value blank for delete preview")
    if kind=="CNAME" and desired==owner:
        raise ValueError("Self-referencing CNAME")
    selected=[]
    other=0
    for row in records:
        if not isinstance(row,dict): raise ValueError("Invalid DNS inventory item")
        raw=row.get("name")
        if not isinstance(raw,str):raise ValueError("Missing record owner")
        # Provider can return wildcard and service labels. Compare names without trying to
        # validate unrelated records as hostnames.
        existing=raw.strip().lower().rstrip(".")
        if existing in ("","@"):existing=zone
        elif existing!=zone and not existing.endswith("."+zone):existing+="."+zone
        if existing!=owner: continue
        rtype=str(row.get("type","")).upper()
        if rtype==kind:
            selected.append(row)
        elif rtype=="CNAME" or kind=="CNAME":
            other+=1
    result={"matching":len(selected),"conflicts":other,"status":"REVIEW"}
    if other:return result
    if any(r.get("disabled") is True for r in selected):return result
    if len(selected)>1:
        # No implicit selection or removal of multi-value RRsets.
        return result
    old=None
    if selected:
        old=record_value(kind,selected[0].get("content",""))
    if operation=="create":
        result["status"]="NO_CHANGE" if selected and old==desired else "REVIEW" if selected else "CREATE_PREVIEW"
    elif operation=="update":
        result["status"]="REVIEW" if not selected else "NO_CHANGE" if old==desired else "UPDATE_PREVIEW"
    else:
        result["status"]="DELETE_PREVIEW" if selected else "NO_CHANGE"
    return result

def main():
    try:
        if os.getenv("SEUS_MODE","plan")!="plan":raise ValueError("Generic DNS changes are preview-only")
        zone=valid_domain(os.getenv("SEUS_TARGET_DOMAIN",""))
        if zone in DELEGATION_HOLD or any(zone.endswith("."+x) for x in DELEGATION_HOLD):
            raise ValueError("Delegation pending; generic DNS preview is paused for this target")
        _,rows=read_zone(os.getenv("SEUS_API_TOKEN",""),zone)
        result=preview(zone,rows,os.getenv("DNS_ACTION",""),os.getenv("DNS_TYPE",""),
                       os.getenv("DNS_NAME",""),os.getenv("DNS_PUBLIC_VALUE",""))
        lines=["## DNS change preview (read-only)","","Result: "+result["status"],
               "Matching records: "+str(result["matching"]),"CNAME conflicts: "+str(result["conflicts"]),
               "No DNS values, credentials or IDs logged. No write sent."]
        report="\n".join(lines)+"\n"
        print(report)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(report)
        return 1 if result["status"]=="REVIEW" else 0
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__":sys.exit(main())
