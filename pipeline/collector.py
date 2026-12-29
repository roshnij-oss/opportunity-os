"""Collection with source-specific parsers: robots.txt, crawl-delay and rate limit, then fetch and parse.
collect.py keeps the generic helpers (Throttle, robots, parse_feed, parse_json). This module adds parser plug-ins.
It also tells the caller HOW FAR it got (trace), so a run can report 'blocked before contact', 'answered but unparseable', etc."""
import _paths,urllib.parse as up
from collect import robots,parse_feed,parse_json
from parsers import PARSERS
from refresh import FetchError,UA
class ParseFailed(Exception):
    """The source answered, but its content could not be parsed."""
def collect(s,get,th,limit=100,trace=None):
    r=robots(s["url"],get)
    if r is not None and not r.can_fetch(UA,s["url"]):raise FetchError("robots.txt disallows this URL")
    th.wait(up.urlparse(s["url"]).netloc,max(s.get("rate_limit_seconds",5),(r.crawl_delay(UA) or 0) if r is not None else 0))
    if trace is not None:trace["requested"]=True    # we are about to contact the source URL itself
    t=get(s["url"])
    if trace is not None:trace["response"]=True     # the source answered
    try:items=PARSERS[s["parser"]](t,s) if s.get("parser") else parse_json(t,s["mapping"]) if s["method"]=="json_api" else parse_feed(t)
    except Exception as e:raise ParseFailed(f"{type(e).__name__}: {e}"[:150]) from e
    return items[:limit]
