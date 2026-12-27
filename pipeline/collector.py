"""Collection with source-specific parsers: robots.txt, crawl-delay and rate limit, then fetch and parse.
collect.py keeps the generic helpers (Throttle, robots, parse_feed, parse_json). This module adds parser plug-ins."""
import _paths,urllib.parse as up
from collect import robots,parse_feed,parse_json
from parsers import PARSERS
from refresh import FetchError,UA
def collect(s,get,th,limit=100):
    r=robots(s["url"],get)
    if r is not None and not r.can_fetch(UA,s["url"]):raise FetchError("robots.txt disallows this URL")
    th.wait(up.urlparse(s["url"]).netloc,max(s.get("rate_limit_seconds",5),(r.crawl_delay(UA) or 0) if r is not None else 0))
    t=get(s["url"])
    items=PARSERS[s["parser"]](t,s) if s.get("parser") else parse_json(t,s["mapping"]) if s["method"]=="json_api" else parse_feed(t)
    return items[:limit]
