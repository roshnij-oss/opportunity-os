"""Codeforces API contest.list -> raw items. Keeps only upcoming contests (phase BEFORE) that have a start time.
It states only what the API gives: name, id, type, start time and duration. It never invents deadlines."""
import json
from datetime import datetime,timezone
from . import parser
@parser("codeforces_contests")
def parse(text,source):
    d=json.loads(text)
    if d.get("status")!="OK":raise ValueError("Codeforces API returned status "+str(d.get("status")))
    out=[]
    for c in d.get("result",[]):
        if c.get("phase")!="BEFORE" or "startTimeSeconds" not in c:continue
        start=datetime.fromtimestamp(c["startTimeSeconds"],timezone.utc).isoformat(timespec="minutes").replace("+00:00","Z")
        out.append({"title":c["name"],"link":f"https://codeforces.com/contest/{c['id']}","description":f"Codeforces contest (type {c.get('type','unknown')}). Starts {start}; lasts {c.get('durationSeconds',0)/3600:g} hours. Registration details are on the contest page.","published":"","deadline":None})
    return out
