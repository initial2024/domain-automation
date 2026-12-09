"""Inspect DNS record naming conventions without printing customer data."""
import os
from urllib.parse import quote
from scripts.seus_method_audit import call


def main():
    token=os.getenv("SEUS_API_TOKEN","")
    if not token: raise SystemExit("Missing SEUS secret")
    status, _, z=call(token,"/api/dns/zones")
    if status != 200 or not isinstance(z,dict): raise SystemExit("No zones")
    totals={}
    for zone in z.get("items",[])[:8]:
        ident=str(zone.get("id",""))
        name=str(zone.get("fqdn","")).rstrip(".").lower()
        s,_,detail=call(token,"/api/dns/zones/"+quote(ident,safe=""))
        if s!=200 or not isinstance(detail,dict): continue
        for row in detail.get("records",[]):
            if not isinstance(row,dict): continue
            typ=str(row.get("type","unknown")).upper()
            category = ("at" if row.get("name")=="@" else
                       "fqdn" if str(row.get("name","")).rstrip(".").lower()==name else
                       "empty" if not row.get("name") else "other")
            key=(typ,category, type(row.get("priority")).__name__)
            totals[key]=totals.get(key,0)+1
    lines=["## SEUS DNS record shape (non-sensitive aggregates)","",
        "| Type | Name convention | Priority type | Count |",
        "|---|---|---|---:|"]
    for (typ,cat,pr),count in sorted(totals.items()):
        lines.append("| %s | %s | %s | %s |"%(typ,cat,pr,count))
    print("\n".join(lines))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("\n".join(lines)+"\n\nNo domain names, record values, or secrets logged.\n")

if __name__=="__main__":
    main()
