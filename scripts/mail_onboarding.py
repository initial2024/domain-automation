"""Read-only cross-provider mail onboarding check; never prints TXT values or aliases."""
import json
import os
import re
import sys
import urllib.request
import urllib.error
from urllib.parse import urlencode
from scripts.extra_providers import fe_inventory, NoRedirect

TARGETS=("typical.kk5.uk","upice.wwxx.uk","noviq.wwxx.uk")
EXPECTED={"mx1.forwardemail.net","mx2.forwardemail.net"}

def dns_query(domain,kind):
    # No provider credentials are used for public DNS.
    q=urllib.request.Request("https://cloudflare-dns.com/dns-query?"+urlencode({"name":domain,"type":kind}),
         headers={"Accept":"application/dns-json","User-Agent":"domain-automation/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect).open(q,timeout=15) as r:
            raw=r.read(200001)
            if len(raw)>200000: raise ValueError("DNS response too large")
            obj=json.loads(raw)
        if not isinstance(obj,dict) or type(obj.get("Status")) is not int:
            raise ValueError("Unrecognized DNS response")
        if obj["Status"] not in (0,3):
            raise ValueError("DNS resolver reported failure")
        answers=obj.get("Answer",[])
        if not isinstance(answers,list) or any(not isinstance(a,dict) for a in answers):
            raise ValueError("Invalid DNS answer")
        return answers
    except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,OSError,ValueError):
        raise ValueError("Public DNS query failed") from None

def mx_status(answers):
    pairs=[]
    for r in answers:
        if r.get("type")!=15: continue
        m=re.fullmatch(r"(\d+)\s+(\S+)",str(r.get("data","")).strip())
        if not m: return "INVALID"
        pairs.append((int(m.group(1)),m.group(2).lower().rstrip(".")))
    if not pairs: return "MISSING"
    if set(pairs)=={(0,x) for x in EXPECTED} and len(pairs)==2: return "READY"
    return "REVIEW"

def txt_status(answers):
    markers=0
    verification=0
    for r in answers:
        if r.get("type")!=16: continue
        # DNS JSON represents TXT as quoted strings; join the chunks.
        value=str(r.get("data","")).strip()
        chunks=re.findall(r'"((?:[^"\\]|\\.)*)"',value)
        if chunks: value="".join(chunks)
        if value.lower().startswith("forward-email="): markers+=1
        elif value.lower().startswith("forward-email-site-verification="): verification+=1
    return ("PRESENT" if markers else "MISSING"),("PRESENT" if verification else "NONE")

def check_domain(domain,rows):
    matched=[x for x in rows if str(x.get("name","")).lower().rstrip(".")==domain]
    if len(matched)>1: raise ValueError("Duplicate Forward Email domain entries")
    if not matched:
        provider="NOT_REGISTERED"
    elif matched[0].get("has_mx_record") is True and matched[0].get("has_txt_record") is True:
        provider="VERIFIED_FLAGS"
    else:
        provider="REVIEW"
    mx=mx_status(dns_query(domain,"MX"))
    txt,verification=txt_status(dns_query(domain,"TXT"))
    return provider,mx,txt,verification

def main():
    try:
        rows=fe_inventory(os.environ.get("FORWARDEMAIL_API_TOKEN",""))
        lines=["## Mail onboarding readiness (read-only)","",
               "| Target | Forward Email account flags | Public MX | Forwarding TXT marker | Verification TXT marker |",
               "|---|---|---|---|---|"]
        review=0
        for i,domain in enumerate(TARGETS,1):
            provider,mx,txt,verification=check_domain(domain,rows)
            lines.append("| %d | %s | %s | %s | %s |"%(i,provider,mx,txt,verification))
            review+=int(provider!="VERIFIED_FLAGS" or mx!="READY" or txt!="PRESENT")
        lines+=["","Target order is the reviewed three-domain onboarding list.",
                "DNS marker presence cannot prove the forwarding destination, webhook authentication, or mail delivery.",
                "No credentials, TXT values, aliases, or mailbox addresses are printed.",
                "No provider writes or Orbit changes performed."]
        report="\n".join(lines)+"\n"
        print(report)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(report)
        if review: print("::warning::One or more target domains need onboarding review")
        return 0
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__": sys.exit(main())
