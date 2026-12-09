"""Shared fail-closed policy for domain automation; no credentials or provider calls."""
import os

# The operator has explicitly said these domains' delegation is pending.
# Clearing this hold requires a reviewed code change after actual approval.
REVIEWED_MAIL_TARGETS=frozenset(("typical.kk5.uk","upice.wwxx.uk","noviq.wwxx.uk"))
DELEGATION_HOLD=frozenset(REVIEWED_MAIL_TARGETS)

def require_unheld(domain):
    name=domain.strip().lower().rstrip(".")
    if name in DELEGATION_HOLD or any(name.endswith("."+d) for d in DELEGATION_HOLD):
        raise ValueError("Domain delegation approval pending; production mutation prohibited")

def require_owner_dispatch():
    expected={"GITHUB_REPOSITORY":"initial2024/domain-automation","GITHUB_ACTOR":"initial2024",
              "GITHUB_TRIGGERING_ACTOR":"initial2024","GITHUB_EVENT_NAME":"workflow_dispatch",
              "GITHUB_REF":"refs/heads/main"}
    if any(os.environ.get(k)!=v for k,v in expected.items()):
        raise ValueError("Production mutation requires owner dispatch on main")
