"""Step 3-4: normalisation and validation. Never guesses: a deadline is kept only if the source gave an ISO date."""
import _paths,hashlib,re,urllib.parse as up
from datetime import date
from refresh import norm,canon
def cid(link):return hashlib.sha1(canon(link).encode()).hexdigest()[:12]
def iso_date(v):
    m=re.match(r"\d{4}-\d\d-\d\d",str(v or ""))
    if not m:return None
    try:date.fromisoformat(m.group());return m.group()
    except ValueError:return None
def normalise(raw,src,now):
    link=(raw.get("link") or "").strip();d=iso_date(raw.get("deadline"))
    return {"id":cid(link) if link else None,"title":" ".join(norm(raw.get("title") or "").split())[:200],"link":link,"description":norm(raw.get("description") or "")[:500],"deadline":d,"deadline_unparsed":bool(raw.get("deadline")) and d is None,"published":(raw.get("published") or "")[:40],"source_id":src["id"],"source_name":src["name"],"organisation":src["organisation"],"category":src["categories"][0] if len(src["categories"])==1 else None,"country":list(src["country"]),"found_at":now}
def issues(c):
    out=[];p=up.urlsplit(c["link"])
    if len(c["title"])<5:out.append("title missing or too short")
    if p.scheme!="https":out.append("link must be https")
    if p.username or p.password:out.append("link contains credentials")
    if "." not in (p.hostname or ""):out.append("link host invalid")
    return out
def missing(c):return [f for f in("category","description","deadline") if not c.get(f)]