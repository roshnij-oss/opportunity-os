#!/usr/bin/env python3
"""Discovery run. Writes only sources.json (health), candidates.json, discovery_log.json and the audit log.
It NEVER touches listings.json. Exit: 0 script finished ok, 1 some sources failed, 2 all tried sources failed, 3 error.
Exit 0 means only that the SCRIPT finished. The report says whether any source was actually contacted."""
import _paths,argparse,json,pathlib,sys,time,traceback
from datetime import datetime,timezone
from candidates import upsert
from collect import Throttle
from collector import ParseFailed,collect
from normalise import issues,normalise
from refresh import fetch,wjson
from registry import describe,due,health,skip_reason,validate_sources
SKIPS=("skipped_manual","skipped_disabled","skipped_permission_unreviewed","skipped_permission_denied","skipped_not_due")
WHY={"skipped_manual":"manual source: a person checks it, it is never fetched","skipped_disabled":"enabled is false","skipped_permission_unreviewed":"automation_permitted is not 'yes' with a named terms reviewer","skipped_permission_denied":"automation_permitted is 'no'"}
def run_with_report(root,now=None,get=fetch,sleep=time.sleep,clock=time.monotonic,only=None,force=False):
    root=pathlib.Path(root);nd=now or datetime.now(timezone.utc);now=nd.isoformat(timespec="seconds");today=nd.date().isoformat()
    rj=lambda n,d:json.loads((root/"data"/n).read_text(encoding="utf-8")) if (root/"data"/n).exists() else d
    S=rj("sources.json",{"sources":[]});L=rj("listings.json",[]);C=rj("candidates.json",[]);ev=[];out=[]
    e=validate_sources(S)
    if e:raise SystemExit("sources.json is invalid:\n"+"\n".join(e))
    if only and not any(s["id"]==only for s in S["sources"]):raise SystemExit(f"no source with id {only!r} in data/sources.json")
    def A(k,i=None,**d):ev.append({"at":now,"event":k,"id":i,**d})
    th=Throttle(clock,sleep);tried=bad=0
    for s in S["sources"]:
        if only and s["id"]!=only:continue
        st=s.setdefault("status",{});rec={"source":s["id"],"name":s["name"]};why=skip_reason(s)
        if why:
            st["health"]=health(s);st["last_outcome"]=why;out.append({**rec,"outcome":why,"requested":False,"reason":WHY[why]});continue
        if not due(s,nd,force):
            hrs=(nd-datetime.fromisoformat(st["last_attempt"])).total_seconds()/3600
            out.append({**rec,"outcome":"skipped_not_due","requested":False,"reason":f"last attempt {hrs:.0f}h ago; check_frequency is {s['check_frequency']}"});continue
        tried+=1;st["last_attempt"]=now;st["checks"]=st.get("checks",0)+1;trace={}
        try:raw=collect(s,get,th,trace=trace)
        except Exception as x:
            bad+=1;stage="parse" if isinstance(x,ParseFailed) else "fetch";oc=stage+"_failed"
            st.update(failures=st.get("failures",0)+1,error=str(x)[:150],last_outcome=oc);st["health"]=health(s);A("source_failed",None,source=s["id"],stage=stage,error=st["error"])
            out.append({**rec,"outcome":oc,"requested":bool(trace.get("requested")),"response_received":bool(trace.get("response")),"error":st["error"]});continue
        n={"new":0,"changed":0,"unchanged":0,"seen_again":0,"invalid":0,"duplicate_in_feed":0};seen=set()
        for r in raw:
            c=normalise(r,s,now);i=issues(c)
            if i:n["invalid"]+=1;A("item_invalid",None,source=s["id"],issues=i);continue
            if c["id"] in seen:n["duplicate_in_feed"]+=1;continue
            seen.add(c["id"])
            n[upsert(C,L,c,now,today,A)]+=1
        oc="fetched_successfully" if n["new"] else "no_new_candidates"
        st.update(last_success=now,failures=0,error=None,last_item_count=len(raw),ok_count=st.get("ok_count",0)+1,last_outcome=oc);st["health"]=health(s)
        out.append({**rec,"outcome":oc,"requested":True,"response_received":True,"items_parsed":len(raw),**n})
    for c in C:
        if c["status"]=="pending_review" and c.get("deadline") and c["deadline"]<today:c["status"]="expired";A("candidate_expired",c["id"])
    count=lambda k:sum(1 for r in out if r["outcome"]==k)
    summary={"sources_registered":len(S["sources"]),"sources_in_this_run":len(out),"eligible_to_run":sum(1 for s in S["sources"] if (not only or s["id"]==only) and skip_reason(s) is None),"due_this_run":tried,"source_url_requested":sum(1 for r in out if r["requested"]),"fetch_succeeded":sum(1 for r in out if r.get("response_received")),"fetch_failed":count("fetch_failed"),"parse_failed":count("parse_failed"),"fetched_with_new_candidates":count("fetched_successfully"),"fetched_zero_new_candidates":count("no_new_candidates"),"new_candidates":sum(r.get("new",0) for r in out),"skipped":{k:count(k) for k in SKIPS}}
    A("discovery_run",None,**summary)
    rep={"run_at":now,"summary":summary,"results":out,"listings_past_deadline":[o["id"] for o in L if o.get("deadline") and o["deadline"]<today],"note":"discovery never modifies listings.json"}
    wjson(root/"data/sources.json",S);wjson(root/"data/candidates.json",C);wjson(root/"data/discovery_log.json",rep)
    with open(root/"data/audit_log.jsonl","a",encoding="utf-8") as f:
        for x in ev:f.write(json.dumps(x,ensure_ascii=False)+"\n")
    return (0 if not bad else 2 if bad==tried else 1),rep
def run(*a,**k):return run_with_report(*a,**k)[0]
def format_report(rep):
    sm=rep["summary"];sk=sm["skipped"];L=[f"Discovery run {rep['run_at']}","Per source:"]
    for r in rep["results"]:
        extra=r.get("reason") or r.get("error") or f"{r['items_parsed']} items read; new {r['new']}, changed {r['changed']}, unchanged {r['unchanged']}, invalid {r['invalid']}, repeated in feed {r['duplicate_in_feed']}"
        L.append(f"  [{r['outcome']}] {r['source']}: {extra}"+("" if r["requested"] else "  (source URL not contacted)"))
    if not rep["results"]:L.append("  (no sources in this run)")
    L+=["Summary:",f"  Sources registered:                      {sm['sources_registered']}",f"  Eligible to run (enabled, permission yes, terms reviewed, not manual): {sm['eligible_to_run']}",f"  Due this run:                            {sm['due_this_run']}",f"  Source URL actually contacted:           {sm['source_url_requested']}",f"  Answered (fetch succeeded):              {sm['fetch_succeeded']}",f"  Fetch failed (incl. blocked by robots):  {sm['fetch_failed']}",f"  Answered but could not be parsed:        {sm['parse_failed']}",f"  Answered with new candidates:            {sm['fetched_with_new_candidates']}",f"  Answered with zero new candidates:       {sm['fetched_zero_new_candidates']}",f"  New candidates discovered:               {sm['new_candidates']}",f"  Skipped: manual {sk['skipped_manual']}, disabled {sk['skipped_disabled']}, permission unreviewed {sk['skipped_permission_unreviewed']}, permission denied {sk['skipped_permission_denied']}, not due {sk['skipped_not_due']}"]
    if sm["source_url_requested"]==0:L.append("RESULT: the script finished normally, but NO source was contacted, so nothing was discovered. (Expected while every source is disabled, manual, unreviewed or not due.)")
    else:L.append(f"RESULT: {sm['source_url_requested']} source(s) contacted; {sm['fetch_succeeded']} answered, {sm['fetch_failed']} fetch failed, {sm['parse_failed']} unparseable; {sm['new_candidates']} new candidate(s) waiting for human review (nothing is published automatically).")
    return "\n".join(L)
def print_catalogue(root):
    S=json.loads((pathlib.Path(root)/"data/sources.json").read_text(encoding="utf-8"));e=validate_sources(S)
    for s in S["sources"]:print(" | ".join(f"{k}={v}" for k,v in describe(s).items()) if not any(x.startswith(s.get("id","?")+":") for x in e) else f"{s.get('id','?')}: INCOMPLETE")
    print(f"{len(S['sources'])} sources, {sum(1 for s in S['sources'] if skip_reason(s) is None)} runnable, {len(e)} problems");print("\n".join(e));return 1 if e else 0
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--root",default=str(_paths.R));a.add_argument("--only");a.add_argument("--force",action="store_true",help="ignore check_frequency");a.add_argument("--list",action="store_true",help="show the source catalogue (no network)");x=a.parse_args()
    if x.list:sys.exit(print_catalogue(x.root))
    try:code,rep=run_with_report(x.root,only=x.only,force=x.force);print(format_report(rep))
    except SystemExit as e:print(e);code=3
    except Exception:traceback.print_exc();code=3
    print(f"Exit code {code}: "+{0:"script finished OK",1:"script finished; some sources failed",2:"script finished; every source that was tried failed",3:"script error (see above)"}[code]);sys.exit(code)
