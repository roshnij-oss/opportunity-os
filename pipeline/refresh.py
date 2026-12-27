#!/usr/bin/env python3
"""Source checker. It records checks, flags changes and PROPOSES deadline changes for a human.
It never publishes, never overwrites verified fields, and never counts a failed check as success.
Exit codes: 0 all ok, 1 some sources failed, 2 every source failed, 3 unexpected error."""
import argparse,hashlib,json,os,pathlib,re,sys,time,traceback,urllib.error,urllib.parse as up,urllib.request,urllib.robotparser as rp
from datetime import datetime,timedelta,timezone
UA="OpportunityOS-refresh/0.2 (student project)";MAX=2_000_000;TIMEOUT=15
class FetchError(Exception):code=None
def fetch(url,timeout=None,tries=2,sleep=time.sleep):
    if up.urlparse(url).scheme not in("http","https"):raise FetchError("only http(s) URLs are allowed")
    err=None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=timeout or TIMEOUT) as r:
                b=r.read(MAX+1)
            if len(b)>MAX:raise FetchError("response too large")
            return b.decode("utf-8","replace")
        except FetchError:raise
        except urllib.error.HTTPError as e:
            err=e
            if e.code<500:break
        except Exception as e:err=e
        if i<tries-1:sleep(1+i)
    f=FetchError(f"{type(err).__name__}: {err}"[:150]);f.code=getattr(err,"code",None);raise f
def allowed(url,get=fetch):
    p=up.urlparse(url);r=rp.RobotFileParser()
    try:r.parse(get(f"{p.scheme}://{p.netloc}/robots.txt").splitlines())
    except FetchError as e:
        if e.code==404:return True
        raise
    return r.can_fetch(UA,url)
def norm(h):
    h=re.sub(r"(?is)<(script|style).*?</\1>","",h);return re.sub(r"\s+"," ",re.sub(r"(?s)<[^>]+>"," ",h)).strip()
def canon(u):
    p=up.urlsplit(u.strip());q=sorted((k,v) for k,v in up.parse_qsl(p.query) if not k.startswith("utm_") and k not in("fbclid","ref"))
    return up.urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip("/") or "/",up.urlencode(q),""))
def wjson(path,obj):
    t=pathlib.Path(str(path)+".tmp");t.write_text(json.dumps(obj,indent=1,ensure_ascii=False),encoding="utf-8");os.replace(t,path)
def parse_deadline(t,w,nd):
    m=re.search(w["deadline_regex"],t)
    if not m:return None
    try:d=datetime.strptime(m.group(1),w.get("date_format","%d %B %Y")).date()
    except ValueError:return None
    return d.isoformat() if nd.date()-timedelta(days=365)<=d<=nd.date()+timedelta(days=1095) else None
def run(root,now=None,get=fetch,ok=allowed):
    root=pathlib.Path(root);nd=now or datetime.now(timezone.utc);now=nd.isoformat(timespec="seconds")
    L=json.loads((root/"data/listings.json").read_text(encoding="utf-8"));log=[];ev=[]
    def A(kind,i=None,**d):ev.append({"at":now,"event":kind,"id":i,**d})
    for o in L:
        w=o.get("watch");i=o["id"]
        if not w:log.append({"id":i,"result":"not_watched"});continue
        c=o.setdefault("check",{});c["last_attempt"]=now
        try:
            if not ok(w["url"]):raise FetchError("robots.txt disallows this URL")
            t=norm(get(w["url"]))
        except Exception as e:
            c.update(result="unreachable",error=str(e)[:150],failures=c.get("failures",0)+1);A("check_failed",i,error=c["error"])
            if c["failures"]>=3 and not o.get("needs_review"):o["needs_review"]=True;A("needs_review_set",i,reason="3 consecutive failed checks")
            log.append({"id":i,"result":"unreachable","error":c["error"]});continue
        h=hashlib.sha256(t.encode()).hexdigest();prev=c.get("content_hash")
        c.update(result="ok",last_success=now,failures=0,error=None,content_hash=h)
        if prev is None:A("baseline_recorded",i)
        elif prev!=h:o["needs_review"]=True;c["changed_at"]=now;A("content_changed",i,url=w["url"])
        else:c["last_unchanged_at"]=now;A("check_ok_unchanged",i)
        if w.get("deadline_regex"):
            d=parse_deadline(t,w,nd)
            if d and d!=o.get("deadline") and not any(p["field"]=="deadline" and p["proposed"]==d and p["status"]=="pending_review" for p in o.get("proposed",[])):
                o.setdefault("proposed",[]).append({"field":"deadline","current":o.get("deadline"),"proposed":d,"source":w["url"],"found_at":now,"status":"pending_review"});o["needs_review"]=True;A("proposal_created",i,field="deadline",proposed=d)
        log.append({"id":i,"result":"ok","needs_review":bool(o.get("needs_review"))})
    wjson(root/"data/listings.json",L);wjson(root/"data/refresh_log.json",{"run_at":now,"results":log})
    with open(root/"data/audit_log.jsonl","a",encoding="utf-8") as fh:
        for e in ev:fh.write(json.dumps(e,ensure_ascii=False)+"\n")
    chk=[x for x in log if x.get("result") in("ok","unreachable")];bad=[x for x in chk if x["result"]=="unreachable"]
    return 0 if not bad else 2 if len(bad)==len(chk) else 1
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--root",default=str(pathlib.Path(__file__).resolve().parent.parent));r=a.parse_args().root
    try:code=run(r)
    except Exception:
        traceback.print_exc();pathlib.Path(r,"data/refresh_log.json").write_text(json.dumps({"run_at":datetime.now(timezone.utc).isoformat(),"error":"unexpected failure, see CI log"}));code=3
    print({0:"all sources ok",1:"some sources failed",2:"every source failed",3:"unexpected error"}[code]);sys.exit(code)