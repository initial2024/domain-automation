"""Compare SEUS-assigned name servers with two public recursive DNS resolvers."""
import json,os,sys,urllib.request,urllib.error
from urllib.parse import urlencode
from scripts.seus_daily import api_get, items_from
from scripts.mail_onboarding import TARGETS
from scripts.extra_providers import NoRedirect

RESOLVERS=("https://cloudflare-dns.com/dns-query","https://dns.google/resolve")

def norm(s):
    return str(s).strip().lower().rstrip(".")

def lookup(base,domain,kind):
    q=urllib.request.Request(base+"?"+urlencode({"name":domain,"type":kind}),
        headers={"Accept":"application/dns-json","User-Agent":"domain-automation/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect).open(q,timeout=15) as r:
            raw=r.read(200001)
            if len(raw)>200000: raise ValueError()
            obj=json.loads(raw)
        if not isinstance(obj,dict) or type(obj.get("Status")) is not int: raise ValueError()
        status=obj["Status"]
        answers=obj.get("Answer",[])
        if not isinstance(answers,list) or any(not isinstance(a,dict) for a in answers): raise ValueError()
        return status,answers
    except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,OSError,ValueError):
        return None,[]

def ns_compare(domain,expected,result):
    status,answers=result
    if status is None: return "QUERY_ERROR"
    if status==3: return "NXDOMAIN"
    if status!=0: return "DNS_RCODE_%d"%status
    names={norm(a.get("data","")) for a in answers if a.get("type")==2 and norm(a.get("name",""))==domain}
    if not names: return "NO_NS_ANSWER"
    if not expected: return "EXPECTED_UNKNOWN"
    return "MATCH" if names==expected else "DIFFERENT"

def mx_presence(domain,result):
    status,answers=result
    if status is None: return "QUERY_ERROR"
    if status==3: return "NXDOMAIN"
    if status!=0: return "DNS_RCODE_%d"%status
    return "PRESENT" if any(a.get("type")==15 and norm(a.get("name",""))==domain for a in answers) else "NO_MX_ANSWER"

def main():
    try:
        zones=items_from(api_get(os.environ.get("SEUS_API_TOKEN",""),"/api/dns/zones"))
        lines=["## NS delegation and independent public DNS audit","",
               "| Target | Assigned NS count | Cloudflare NS | Google NS | Cloudflare MX | Google MX |",
               "|---|---:|---|---|---|---|"]
        for i,domain in enumerate(TARGETS,1):
            matching=[z for z in zones if norm(z.get("fqdn",""))==domain]
            if len(matching)!=1:
                lines.append("| %d | n/a | ZONE_NOT_UNIQUE | ZONE_NOT_UNIQUE | n/a | n/a |"%i)
                continue
            raw=matching[0].get("driverNsHostnames")
            expected={norm(x) for x in raw if isinstance(x,str) and norm(x)} if isinstance(raw,list) else set()
            ns=[ns_compare(domain,expected,lookup(r,domain,"NS")) for r in RESOLVERS]
            mx=[mx_presence(domain,lookup(r,domain,"MX")) for r in RESOLVERS]
            lines.append("| %d | %d | %s | %s | %s | %s |"%(i,len(expected),*ns,*mx))
        lines+=["","Recursive DNS evidence, not direct parent-zone delegation or SMTP delivery proof.",
                "No NS hostnames, credentials, TXT contents, or private IDs printed. No writes."]
        report="\n".join(lines)+"\n"
        print(report)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(report)
        return 0
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__":sys.exit(main())
