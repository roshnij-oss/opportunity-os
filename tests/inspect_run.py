#!/usr/bin/env python3
"""After a workflow run: `git pull`, then `python tests/inspect_run.py` (compares with the commit before: --base HEAD~1)."""
import argparse,json,pathlib,subprocess,sys
R=pathlib.Path(__file__).resolve().parent.parent;ALLOWED={"check","needs_review","proposed"}
def load(ref):
    t=(R/"data/listings.json").read_text(encoding="utf-8") if ref is None else subprocess.run(["git","show",f"{ref}:data/listings.json"],cwd=R,capture_output=True,text=True,check=True).stdout
    return {o["id"]:o for o in json.loads(t)}
def inspect(before,after,log,audit):
    out=[];bad=0
    out.append(f"Run time: {log.get('run_at','?')}")
    if "error" in log:out.append("RUN ERROR: "+log["error"]);return out,1
    for r in log["results"]:
        if "id" in r:out.append(f"  {r['id']}: {r['result'].upper()}"+(f" - {r['error']}" if r.get("error") else ""))
        elif "feed" in r:out.append(f"  feed {r['feed']}: {r.get('result','new candidate')}")
    for i in sorted(set(before)|set(after)):
        if i not in before or i not in after:out.append(f"UNEXPECTED: listing {i} was {'added' if i in after else 'removed'}");bad+=1;continue
        for k in sorted(set(before[i])|set(after[i])):
            if k not in ALLOWED and before[i].get(k)!=after[i].get(k):out.append(f"UNEXPECTED: {i}.{k} changed: {before[i].get(k)!r} -> {after[i].get(k)!r}");bad+=1
        a=after[i];c=a.get("check",{})
        out.append(f"  {i}: last_verified={a['last_verified']} (unchanged: {before[i]['last_verified']==a['last_verified']}), last_success={c.get('last_success','never')}, needs_review={a.get('needs_review',False)}")
        for p in a.get("proposed",[]):
            if p["status"]=="pending_review":out.append(f"  PROPOSAL for {i}: {p['field']} {p['current']} -> {p['proposed']} (not applied)")
    dp=R/"data/discovery_log.json"
    if dp.exists():
        d=json.loads(dp.read_text())
        for r in d["results"]:out.append(f"  discovery source {r['source']}: {r.get('outcome') or r.get('result')}"+(f" ({r.get('reason') or r.get('error')})" if r.get("reason") or r.get("error") else f" new={r.get('new')}"))
        sm=d.get("summary")
        if sm:out.append(f"  discovery summary: {sm['source_url_requested']} source(s) contacted, {sm['new_candidates']} new candidate(s), {sm['sources_registered']} registered")
        out.append("  (discovery never changes listings; any listing change above would be flagged UNEXPECTED)")
    out.append(f"Audit events this run: {[e['event']+':'+str(e.get('id')) for e in audit if e['at']==log.get('run_at')]}")
    out.append("RESULT: "+("no unexpected changes" if not bad else f"{bad} UNEXPECTED change(s), do not trust this run"));return out,bad
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--base",default="HEAD~1");x=a.parse_args()
    try:before=load(x.base)
    except Exception as e:sys.exit(f"Could not read the previous commit ({x.base}). Is there an earlier commit? {e}")
    log=json.loads((R/"data/refresh_log.json").read_text());au=[json.loads(l) for l in (R/"data/audit_log.jsonl").read_text().splitlines() if l.strip()]
    o,b=inspect(before,load(None),log,au);print("\n".join(o));sys.exit(1 if b else 0)