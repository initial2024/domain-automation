#!/usr/bin/env python3
"""Read-only Forward Email MX readiness audit for SEUS DNS Zones.

Checks existing zone records and never logs domain names or TXT contents.
Not an SMTP delivery test or Orbit mailbox ingress verification.
"""
import os
import sys
from urllib.parse import quote
from scripts.seus_daily import api_get, items_from
from scripts.seus_operations import request, parse_mx_record, mx_plan

EXPECTED={"mx1.forwardemail.net","mx2.forwardemail.net"}


def assess(zone_name,records):
    roots={"@", "", zone_name.lower().rstrip("."), zone_name.lower().rstrip(".")+"."}
    mx=[r for r in records if str(r.get("type","")).upper()=="MX" and str(r.get("name","")).lower() in roots]
    plan=mx_plan(mx,zone_name.lower().rstrip("."))
    unknown=plan["conflicts"]
    txt=any(str(r.get("type","")).upper()=="TXT" and str(r.get("name","")).lower() in roots and
            r.get("disabled") is not True and str(r.get("content","")).strip().lower().startswith("forward-email=")
            for r in records)
    return plan["existing"],unknown,txt


def inspect(token):
    zones=items_from(api_get(token,"/api/dns/zones"))
    counts={"zones":len(zones),"mx_ready":0,"mx_partial":0,"mx_absent":0,
            "mx_conflict_zones":0,"forwardemail_txt_zones":0,"record_read_errors":0,
            "mx_content_exact":0,"mx_content_embedded_priority":0,
            "mx_content_provider_like":0,"mx_content_other":0,"mx_priority_nonzero":0}
    for zone in zones:
        zid=zone.get("id")
        name=zone.get("fqdn")
        if not isinstance(zid,str) or not isinstance(name,str):
            counts["record_read_errors"]+=1
            continue
        try:
            detail=request(token,"GET","/api/dns/zones/"+quote(zid,safe=""))
            if not isinstance(detail,dict) or not isinstance(detail.get("records"),list):
                counts["record_read_errors"]+=1
                continue
            found,other,txt=assess(name,detail["records"])
            roots={"@", "", name.lower().rstrip("."), name.lower().rstrip(".")+"."}
            for row in detail["records"]:
                if str(row.get("type","")).upper()!="MX" or str(row.get("name","")).lower() not in roots:
                    continue
                value=str(row.get("content","")).strip().lower().rstrip(".")
                if row.get("priority")!=0:
                    counts["mx_priority_nonzero"]+=1
                if value in EXPECTED:
                    counts["mx_content_exact"]+=1
                elif any(value==p+" "+host for p in ("0","10","20") for host in EXPECTED):
                    counts["mx_content_embedded_priority"]+=1
                elif "forwardemail.net" in value:
                    counts["mx_content_provider_like"]+=1
                else:
                    counts["mx_content_other"]+=1
            if found==2 and not other:
                counts["mx_ready"]+=1
            elif found>=1:
                counts["mx_partial"]+=1
            else:
                counts["mx_absent"]+=1
            if other:
                counts["mx_conflict_zones"]+=1
            if txt:
                counts["forwardemail_txt_zones"]+=1
        except ValueError:
            counts["record_read_errors"]+=1
    return counts


def report(counts):
    lines=["## SEUS Forward Email DNS readiness (read-only)","",
           "| Measure | Count |","|---|---:|"]
    lines.extend("| %s | %s |"%(k,v) for k,v in counts.items())
    lines+=["","MX ready means both Forward Email MX targets with priority zero are present.",
            "This does NOT prove webhook routing, mailbox registration or successful SMTP delivery.",
            "DNS record values, private TXT contents, zone names and API tokens are never logged.",
            "No DNS writes or Orbit production modifications were performed."]
    return "\n".join(lines)+"\n"


def main():
    try:
        counts=inspect(os.getenv("SEUS_API_TOKEN","").strip())
        result=report(counts)
        print(result)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(result)
        if counts["record_read_errors"]:
            print("::warning::Some DNS Zones were not readable; mail DNS audit incomplete")
        if counts["mx_conflict_zones"]:
            print("::warning::MX conflicts or duplicate/disabled MX records require review")
        return 0 if not counts["record_read_errors"] else 1
    except ValueError as exc:
        print("::error::"+str(exc))
        return 2


if __name__=="__main__":
    sys.exit(main())
