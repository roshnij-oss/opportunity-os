#!/usr/bin/env python3
"""Human review tool. Usage: review.py accept|reject <id> <proposal#> --by NAME | confirm <id> --by NAME"""
import argparse,json,pathlib,sys
from datetime import datetime,timezone
sys.path.insert(0,str(pathlib.Path(__file__).parent));from refresh import wjson
def review(root,cmd,lid,idx,by,now=None):
    root=pathlib.Path(root);now=now or datetime.now(timezone.utc);ts=now.isoformat(timespec="seconds");lp=root/"data/listings.json"
    L=json.loads(lp.read_text(encoding="utf-8"));o=next((x for x in L if x["id"]==lid),None)
    if not o:raise SystemExit(f"no listing {lid}")
    if not by:raise SystemExit("--by NAME is required")
    ev={"at":ts,"event":"review_"+cmd,"id":lid,"by":by}
    if cmd in("accept","reject"):
        p=o["proposed"][idx]
        if p["status"]!="pending_review":raise SystemExit("proposal is not pending")
        p["status"]="accepted" if cmd=="accept" else "rejected";p["reviewed_by"]=by;p["reviewed_at"]=ts;ev.update(field=p["field"],old=o.get(p["field"]),proposed=p["proposed"])
        if cmd=="accept":o.setdefault("history",[]).append({"at":ts,"field":p["field"],"old":o.get(p["field"]),"new":p["proposed"],"source":p["source"],"by":by});o[p["field"]]=p["proposed"];o["last_verified"]=ts[:10];o["verified_by"]=f"person: {by}"
    elif cmd=="confirm":
        o["needs_review"]=False;o["last_verified"]=ts[:10];o["verified_by"]=f"person: {by}"
    wjson(lp,L)
    with open(root/"data/audit_log.jsonl","a",encoding="utf-8") as f:f.write(json.dumps(ev)+"\n")
    return o
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("cmd",choices=["accept","reject","confirm"]);a.add_argument("id");a.add_argument("index",nargs="?",type=int,default=0);a.add_argument("--by");a.add_argument("--root",default=str(pathlib.Path(__file__).resolve().parent.parent));x=a.parse_args()
    review(x.root,x.cmd,x.id,x.index,x.by);print("done")
