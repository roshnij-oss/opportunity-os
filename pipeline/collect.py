"""Step 1-2: collection and parsing. Respects robots.txt, crawl-delay and a per-source rate limit."""
import _paths,json,time,urllib.parse as up,urllib.robotparser as rp
import xml.etree.ElementTree as ET
from refresh import FetchError,UA
class Throttle:
    def __init__(s,clock=time.monotonic,sleep=time.sleep):s.clock,s.sleep,s.last=clock,sleep,{}
    def wait(s,host,delay):
        t=s.last.get(host)
        if t is not None and delay-(s.clock()-t)>0:s.sleep(delay-(s.clock()-t))
        s.last[host]=s.clock()
def robots(url,get):
    p=up.urlparse(url);r=rp.RobotFileParser()
    try:r.parse(get(f"{p.scheme}://{p.netloc}/robots.txt").splitlines())
    except FetchError as e:
        if e.code==404:return None
        raise
    return r
def first(ch,*names):  # not "a or b": an XML element with no children is falsy
    return next((ch[n] for n in names if n in ch),None)
def _t(e):return (e.text or "").strip() if e is not None else ""
def parse_feed(text):
    out=[]
    for it in ET.fromstring(text).iter():
        if it.tag.split("}")[-1] not in("item","entry"):continue
        ch={};links=[]
        for x in it:
            n=x.tag.split("}")[-1]
            links.append(x) if n=="link" else ch.setdefault(n,x)
        l=next((x for x in links if x.get("rel") in(None,"alternate")),links[0] if links else None)
        out.append({"title":_t(ch.get("title")),"link":((_t(l) or l.get("href") or "") if l is not None else "").strip(),"description":_t(first(ch,"description","summary","content")),"published":_t(first(ch,"pubDate","published","updated")),"deadline":None})
    return out
def dig(o,p):
    for k in p.split("."):o=o.get(k) if isinstance(o,dict) else None
    return o
def parse_json(text,m):
    items=dig(json.loads(text),m["items"])
    if not isinstance(items,list):raise ValueError("mapping.items does not point to a list")
    g=lambda i,k:(str(dig(i,m[k]) or "") if m.get(k) else "")
    return [{"title":g(i,"title"),"link":g(i,"link"),"description":g(i,"description"),"published":g(i,"published"),"deadline":dig(i,m["deadline"]) if m.get("deadline") else None} for i in items if isinstance(i,dict)]
def collect(s,get,th,limit=100):
    r=robots(s["url"],get)
    if r is not None and not r.can_fetch(UA,s["url"]):raise FetchError("robots.txt disallows this URL")
    th.wait(up.urlparse(s["url"]).netloc,max(s.get("rate_limit_seconds",5),(r.crawl_delay(UA) or 0) if r is not None else 0))
    t=get(s["url"]);return (parse_json(t,s["mapping"]) if s["method"]=="json_api" else parse_feed(t))[:limit]
