"""Unified renewal readiness, without DNS queries or provider mutations."""
import datetime as dt
import os
import sys
from scripts import wentian_monitor as wt
from scripts import seus_daily as se
from scripts import extra_providers as ep

# These are triage thresholds, NOT a statement of a provider's renewal eligibility.
BUCKETS=("over_30","days_16_30","days_8_15","days_4_7","days_2_3","days_0_1","expired","permanent","unknown")
EXPIRY_FIELDS=tuple(k for k in wt.DATE_FIELDS if k not in ("renewal_date","renewalDate"))

def wentian_expiry(row):
    dates={wt.parse_date(row.get(k)) for k in EXPIRY_FIELDS}
    dates.discard(None)
    return next(iter(dates)) if len(dates)==1 else None

def expiry_for(provider,row):
    if provider=="wentian":
        return wentian_expiry(row)
    if provider=="seus":
        return ep.expiry_date(row.get("expiresAt"))
    if provider=="transfur":
        return ep.expiry_date(row.get("expires_at"))
    raise ValueError("Unknown provider")

def classify(provider,rows,today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    counts=dict.fromkeys(BUCKETS,0)
    nearest=None
    for row in rows:
        if not isinstance(row,dict):
            counts["unknown"]+=1
            continue
        if provider=="transfur":
            p=row.get("is_permanent")
            if type(p) is not bool:
                counts["unknown"]+=1
                continue
            if p:
                counts["permanent"]+=1
                continue
        expiry=expiry_for(provider,row)
        if expiry is None:
            counts["unknown"]+=1
            continue
        days=(expiry-today).days
        if provider=="seus":
            claimed=row.get("daysToExpiry")
            if type(claimed) is not int or abs(claimed-days)>2:
                counts["unknown"]+=1
                continue
        nearest=days if nearest is None else min(nearest,days)
        key=("expired" if days<0 else "days_0_1" if days<=1 else "days_2_3" if days<=3 else "days_4_7" if days<=7 else "days_8_15" if days<=15 else "days_16_30" if days<=30 else "over_30")
        counts[key]+=1
    counts["total"]=len(rows)
    counts["review_0_30"]=sum(counts[k] for k in BUCKETS[1:6])
    counts["nearest_days"]=nearest
    return counts

def read_inventory(provider):
    if provider=="wentian":
        return wt.extract_items(wt.fetch(os.getenv("WENTIAN_API_TOKEN","")))
    if provider=="seus":
        return se.items_from(se.api_get(os.getenv("SEUS_API_TOKEN",""),"/api/domains"))
    if provider=="transfur":
        return ep.tf_inventory(os.getenv("TRANSFUR_API_TOKEN",""))
    raise ValueError("Unknown provider")

def main():
    provider=sys.argv[1] if len(sys.argv)==2 else ""
    try:
        counts=classify(provider,read_inventory(provider))
        report=ep.report(provider+" renewal preflight",counts)
        report+="\nRenewal candidates are time-window review only. Writes remain disabled pending provider request contract and real verification.\n"
        print(report)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(report)
        if not counts["total"] or counts["unknown"] or counts["expired"] or counts["review_0_30"]:
            print("::error::Renewal readiness requires review")
            return 1
        print("No renewal due under the 30-day review window. No renewal attempted.")
        return 0
    except ValueError as e:
        print("::error::"+str(e))
        return 2

if __name__=="__main__":sys.exit(main())
