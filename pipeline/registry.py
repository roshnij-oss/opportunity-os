"""Source catalogue (data/sources.json). A source runs only if a person has reviewed its terms. See docs/SOURCES.md."""
import _paths,os
from datetime import datetime
from build import CATS
def https_ok(u):
    u=str(u or "");return u.startswith("https://") or (os.environ.get("OOS_ALLOW_LOCAL_HTTP")=="1" and u.startswith(("http://127.0.0.1","http://localhost")))  # local http is for tests only
METHODS={"rss","atom","json_api","manual"};PERMIT={"yes","no","unreviewed"}
FREQ={"always":0,"daily":1,"weekly":7,"monthly":30}  # check_frequency; "always" = every run (for testing)
PUB={"daily","weekly","monthly","irregular","unknown"};INDIA={"yes","partial","no","unknown"}
REQUIRED=("id","name","organisation","official_url","categories","country","india_eligibility","method","update_frequency","check_frequency","automation_permitted","terms_url")
def validate_sources(S):
    from parsers import PARSERS
    errs=[];seen=set()
    for s in S.get("sources",[]):
        i=s.get("id","?");m=s.get("method")
        for k in REQUIRED:
            if not s.get(k):errs.append(f"{i}: missing {k}")
        for k in("official_url","terms_url"):
            if s.get(k) and not https_ok(s[k]):errs.append(f"{i}: {k} must be https")
        if m not in METHODS:errs.append(f"{i}: method must be one of {sorted(METHODS)}")
        if m!="manual" and not https_ok(s.get("url")):errs.append(f"{i}: url must be https")
        if m=="json_api" and not s.get("parser") and not all((s.get("mapping") or {}).get(k) for k in("items","title","link")):errs.append(f"{i}: json_api needs a parser or mapping.items/title/link")
        if s.get("parser") and s["parser"] not in PARSERS:errs.append(f"{i}: unknown parser {s['parser']!r} (known: {sorted(PARSERS)})")
        if any(c not in CATS for c in s.get("categories") or []):errs.append(f"{i}: unknown category")
        if s.get("automation_permitted") not in PERMIT:errs.append(f"{i}: automation_permitted must be yes/no/unreviewed")
        if s.get("check_frequency") not in FREQ:errs.append(f"{i}: check_frequency must be one of {sorted(FREQ)}")
        if s.get("update_frequency") not in PUB:errs.append(f"{i}: update_frequency must be one of {sorted(PUB)}")
        if s.get("india_eligibility") not in INDIA:errs.append(f"{i}: india_eligibility must be one of {sorted(INDIA)}")
        if s.get("automation_permitted") in("yes","no") and not s.get("terms_summary"):errs.append(f"{i}: needs terms_summary (what the terms say, in your own words)")
        if s.get("automation_permitted")=="yes":
            if not s.get("terms_reviewed_by"):errs.append(f"{i}: 'yes' needs terms_reviewed_by (a person's name)")
            if not s.get("terms_reviewed_on"):errs.append(f"{i}: 'yes' needs terms_reviewed_on (YYYY-MM-DD)")
        if i in seen:errs.append(f"{i}: duplicate id")
        seen.add(i)
    return errs
def skip_reason(s):
    """Why a source will NOT be fetched, or None if it is eligible. One reason, checked in this order."""
    if s.get("method")=="manual":return "skipped_manual"
    if not s.get("enabled"):return "skipped_disabled"
    if s.get("automation_permitted")=="no":return "skipped_permission_denied"
    if s.get("automation_permitted")!="yes" or not s.get("terms_reviewed_by"):return "skipped_permission_unreviewed"
    return None
def runnable(s):return skip_reason(s) is None
def health(s):
    st=s.get("status",{})
    if s.get("method")=="manual":return "manual_only"
    if not s.get("enabled"):return "disabled"
    if not runnable(s):return "blocked_terms_unreviewed"
    if not st.get("last_attempt"):return "never_run"
    f=st.get("failures",0);return "failing" if f>=3 else "degraded" if f>=1 else "healthy"
def due(s,nd,force=False):
    la=s.get("status",{}).get("last_attempt")
    if force or not la:return True
    return (nd-datetime.fromisoformat(la)).total_seconds()/3600>=FREQ[s["check_frequency"]]*24-4  # 4h slack for scheduler jitter
def describe(s):
    st=s.get("status",{});c=st.get("checks",0)
    return {"id":s["id"],"name":s["name"],"categories":", ".join(s["categories"]),"coverage":", ".join(s["country"])+" (India: "+s["india_eligibility"]+")","method":s["method"]+("/"+s["parser"] if s.get("parser") else ""),"check":s["check_frequency"],"terms":s["automation_permitted"],"health":health(s),"last_success":(st.get("last_success") or "never")[:10],"reliability":f"{st.get('ok_count',0)}/{c} ok" if c else "no checks yet","last_outcome":st.get("last_outcome","never run")}
