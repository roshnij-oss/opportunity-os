#!/usr/bin/env python3
"""Discovery run. Writes only sources.json (health), candidates.json, discovery_log.json and the audit log.
It NEVER touches listings.json. Exit: 0 ok or nothing to run, 1 some sources failed, 2 all failed, 3 error."""
import _paths,argparse,json,pathlib,sys,time,traceback
from datetime import datetime,timezone
from candidates import upsert
from collect import Throttle
from collector import collect
from normalise import issues,normalise
from refresh import fetch,wjson
from registry import describe,due,health,runnable,validate_sources
def run(root,now=None,get=fetch,sleep=time.sleep,clock=time.monotonic,only=None,force=False):
    root=pathlib.Path(root);nd=now or datetime.now(timezone.utc);now=nd.isoformat(timespec="seconds");today=nd.date().isoformat()
    rj=lambda n,d:json.loads((root/"data"/n).read_text(encoding="utf-8")) if (root/"data"/n).exists() else d
    S=rj("sources.json",{"sources":[]});L=rj("listings.json",[]);C=rj("candidates.json",[]);ev=[];log=[]
    e=validate_sources(S)
    if e:raise SystemExit("sources.json is invalid:\n"+"\n".join(e))
    def A(k,i=None,**d):ev.append({"at":now,"event":k,"id":i,**d})
    th=Throttle(clock,sleep);tried=bad=0
    for s in S["sources"]:
        if only and s["id"]!=only:continue
        st=s.setdefault("status",{})
        if not runnable(s):st["health"]=health(s);log.append({"source":s["id"],"result":"skipped","reason":st["health"]});continue
        if not due(s,nd,force):log.append({"source":s["id"],"result":"not_due"});continue
        tried+=1;st["last_attempt"]=now;st["checks"]=st.get("checks",0)+1
        try:raw=collect(s,get,th)
        except Exception as x:
            bad+=1;st.update(failures=st.get("failures",0)+1,error=str(x)[:150]);st["health"]=health(s);A("source_failed",None,source=s["id"],error=st["error"]);log.append({"source":s["id"],"result":"failed","error":st["error"]});continue
        n={"new":0,"changed":0,"unchanged":0,"seen_again":0,"invalid":0,"duplicate_in_feed":0};seen=set()
        for r in raw:
            c=normalise(r,s,now);i=issues(c)
            if i:n["invalid"]+=1;A("item_invalid",None,source=s["id"],issues=i);continue
            if c["id"] in seen:n["duplicate_in_feed"]+=1;continue
            seen.add(c["id"])
            n[upsert(C,L,c,now,today,A)]+=1
        st.update(last_success=now,failures=0,error=None,last_item_count=len(raw),ok_count=st.get("ok_count",0)+1);st["health"]=health(s);log.append({"source":s["id"],"result":"ok",**n})
    for c in C:
        if c["status"]=="pending_review" and c.get("deadline") and c["deadline"]<today:c["status"]="expired";A("candidate_expired",c["id"])
    wjson(root/"data/sources.json",S);wjson(root/"data/candidates.json",C)
    wjson(root/"data/discovery_log.json",{"run_at":now,"results":log,"listings_past_deadline":[o["id"] for o in L if o.get("deadline") and o["deadline"]<today],"note":"discovery never modifies listings.json"})
    with open(root/"data/audit_log.jsonl","a",encoding="utf-8") as f:
        for x in ev:f.write(json.dumps(x,ensure_ascii=False)+"\n")
    return 0 if not bad else 2 if bad==tried else 1
def print_catalogue(root):
    S=json.loads((pathlib.Path(root)/"data/sources.json").read_text(encoding="utf-8"));e=validate_sources(S)
    for s in S["sources"]:print(" | ".join(f"{k}={v}" for k,v in describe(s).items()) if not any(x.startswith(s.get("id","?")+":") for x in e) else f"{s.get('id','?')}: INCOMPLETE")
    print(f"{len(S['sources'])} sources, {sum(1 for s in S['sources'] if runnable(s))} runnable, {len(e)} problems");print("\n".join(e));return 1 if e else 0
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--root",default=str(_paths.R));a.add_argument("--only");a.add_argument("--force",action="store_true",help="ignore check_frequency");a.add_argument("--list",action="store_true",help="show the source catalogue (no network)");x=a.parse_args()
    if x.list:sys.exit(print_catalogue(x.root))
    try:code=run(x.root,only=x.only,force=x.force)
    except SystemExit as e:print(e);code=3
    except Exception:traceback.print_exc();code=3
    print({0:"ok (or no sources enabled)",1:"some sources failed",2:"every source failed",3:"unexpected error"}[code]);sys.exit(code)