"""Step 5: duplicates. Same canonical URL = duplicate. Very similar title = possible duplicate (a person decides)."""
import _paths,re
from difflib import SequenceMatcher
from refresh import canon
def kt(t):return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9 ]"," ",t.lower())).strip()
def find_duplicate(c,C,L,threshold=0.88):
    cl=canon(c["link"])
    for o in L:
        if cl in(canon(o["source_url"]),canon(o["official_url"])):return("duplicate",o["id"],1.0)
    for o in C:
        if o["id"]!=c["id"] and canon(o["link"])==cl:return("duplicate",o["id"],1.0)
    best=None
    for o in list(L)+[x for x in C if x["id"]!=c["id"] and x["status"]!="rejected"]:
        r=SequenceMatcher(None,kt(c["title"]),kt(o["title"])).ratio()
        if r>=threshold and (best is None or r>best[2]):best=("possible_duplicate",o["id"],round(r,2))
    return best