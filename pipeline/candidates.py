#!/usr/bin/env python3
"""Step 6-7: candidate storage and HUMAN review. Approval is the only way a candidate becomes a listing.
  python pipeline/candidates.py list [--status pending_review]
  python pipeline/candidates.py show ID
  python pipeline/candidates.py approve ID --by NAME --fill fill.json [--verified]
  python pipeline/candidates.py reject ID --by NAME --reason TEXT"""
import _paths,argparse,hashlib,json,pathlib,re,sys
from datetime import datetime,timezone
import build
from dedupe import find_duplicate
from normalise import missing
from refresh import wjson
FILL_OK={"category","subcategory","organiser","description","eligibility","mode","cost","cost_note","deadline","deadline_type","opens","country","country_scope","education_levels","age_min","age_max","age_note","funding_note","rewards_note","benefits","notes","documents","skills","tasks","watch","official_url"}
def h(c):return hashlib.sha1(json.dumps([c["title"],c["description"],c["deadline"]]).encode()).hexdigest()
def classify(c,C,L,today):
    c["missing"]=missing(c);c["duplicate_of"]=c["similarity"]=None;d=find_duplicate(c,C,L)
    if d:
        c["duplicate_of"],c["similarity"]=d[1],d[2]
        if d[0]=="duplicate":return "duplicate"
    return "expired" if c["deadline"] and c["deadline"]<today else "pending_review"
def upsert(C,L,c,now,today,ev):
    old=next((x for x in C if x["id"]==c["id"]),None)
    if old:
        old["last_seen"]=now
        if old["status"] in("approved","rejected"):return "seen_again"
        if old["hash"]!=h(c):
            f=("title","description","deadline");old.setdefault("changes",[]).append({"at":now,"old":{k:old[k] for k in f},"new":{k:c[k] for k in f}});old.update({k:c[k] for k in f});old["hash"]=h(c);ev("candidate_changed",old["id"]);return "changed"
        return "unchanged"
    c.update(status=classify(c,C,L,today),hash=h(c),last_seen=now,review=None);C.append(c);ev("candidate_added",c["id"],status=c["status"],source=c["source_id"]);return "new"
def _audit(root,e):
    with open(root/"data/audit_log.jsonl","a",encoding="utf-8") as f:f.write(json.dumps(e,ensure_ascii=False)+"\n")
def _load(root):return json.loads((root/"data/listings.json").read_text(encoding="utf-8")),json.loads((root/"data/candidates.json").read_text(encoding="utf-8"))
def approve(root,cid,by,fill,verified=False,now=None):
    root=pathlib.Path(root);now=now or datetime.now(timezone.utc);ts=now.isoformat(timespec="seconds");L,C=_load(root)
    if not by:raise SystemExit("--by NAME is required")
    c=next((x for x in C if x["id"]==cid),None)
    if not c:raise SystemExit(f"no candidate {cid}")
    if c["status"]!="pending_review":raise SystemExit(f"candidate is {c['status']}, only pending_review can be approved")
    bad=set(fill)-FILL_OK
    if bad:raise SystemExit(f"unknown fill keys: {sorted(bad)}")
    l={"id":re.sub(r"[^a-z0-9]+","-",c["title"].lower())[:40].strip("-")+"-"+cid[:6],"title":c["title"],"category":c.get("category"),"organiser":c["organisation"],"source_name":c["source_name"],"source_url":c["link"],"description":c["description"],"deadline":c["deadline"],"country":c["country"],"last_verified":ts[:10],"verification":"verified" if verified else "unverified","verified_by":f"person: {by} (reviewed from candidate {cid})","needs_review":False,"check":{}}
    l.update(fill);l.setdefault("deadline_type","fixed" if l.get("deadline") else "unknown")
    e=[x for x in build.validate(L+[l]) if x.startswith(l["id"]+":")]
    if e:raise SystemExit("cannot approve: "+"; ".join(e))
    L.append(l);c.update(status="approved",listing_id=l["id"],review={"by":by,"at":ts,"verified":verified})
    wjson(root/"data/listings.json",L);wjson(root/"data/candidates.json",C);_audit(root,{"at":ts,"event":"candidate_approved","id":cid,"listing":l["id"],"by":by,"verified":verified});return l
def reject(root,cid,by,reason,now=None):
    root=pathlib.Path(root);now=now or datetime.now(timezone.utc);ts=now.isoformat(timespec="seconds");L,C=_load(root)
    c=next((x for x in C if x["id"]==cid),None)
    if not c or not by or not reason:raise SystemExit("need an existing candidate id, --by and --reason")
    if c["status"] not in("pending_review","expired","duplicate"):raise SystemExit(f"candidate is {c['status']}")
    c.update(status="rejected",review={"by":by,"at":ts,"reason":reason});wjson(root/"data/candidates.json",C);_audit(root,{"at":ts,"event":"candidate_rejected","id":cid,"by":by,"reason":reason})
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("cmd",choices=["list","show","approve","reject"]);a.add_argument("id",nargs="?");a.add_argument("--by");a.add_argument("--fill");a.add_argument("--verified",action="store_true");a.add_argument("--reason");a.add_argument("--status",default="pending_review");a.add_argument("--root",default=str(_paths.R));x=a.parse_args();R=pathlib.Path(x.root)
    if x.cmd=="list":
        for c in _load(R)[1]:
            if c["status"]==x.status:print(c["id"],"|",c["title"],"|",c["source_name"],"|missing:",",".join(c["missing"]) or "none","|possible dup of:",c["duplicate_of"] or "-")
    elif x.cmd=="show":print(json.dumps(next(c for c in _load(R)[1] if c["id"]==x.id),indent=1))
    elif x.cmd=="approve":print("approved as listing:",approve(R,x.id,x.by,json.load(open(x.fill,encoding="utf-8")),x.verified)["id"])
    else:reject(R,x.id,x.by,x.reason);print("rejected")