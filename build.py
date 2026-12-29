#!/usr/bin/env python3
"""Validate listings and build the single-file site. Works from a clean checkout (creates dist/)."""
import argparse,json,pathlib,re,sys
R=pathlib.Path(__file__).resolve().parent
REQ=["id","title","category","organiser","source_name","source_url","official_url","description","eligibility","mode","cost","last_verified","verification"]
CATS={"Competitions","Internships & careers","Education & learning","Government & financial","Travel & exposure","Volunteering & impact","Freebies & benefits","Passions & activities","Student resources"}
D=r"\d{4}-\d\d-\d\d"
BEN={"stipend","reward","certificate","freebie","funding","merchandise","discount","credit"}
FUNDING_STATUSES={"confirmed","scheme_dependent","unconfirmed","not_applicable","unknown"}
def validate(L):
    seen=set();errs=[]
    for o in L:
        i=o.get("id","?")
        for k in REQ:
            if not o.get(k):errs.append(f"{i}: missing {k}")
        for k in("source_url","official_url"):
            if not str(o.get(k,"")).startswith("https://"):errs.append(f"{i}: {k} must be https")
        if o.get("category") not in CATS:errs.append(f"{i}: unknown category")
        if o.get("verification") not in("verified","unverified"):errs.append(f"{i}: bad verification")
        if o.get("cost") not in("free","paid","not_stated"):errs.append(f"{i}: bad cost")
        if o.get("funding_status","unknown") not in FUNDING_STATUSES:errs.append(f"{i}: bad funding_status")
        if o.get("deadline_type") not in(None,"fixed","rolling","unknown"):errs.append(f"{i}: deadline_type must be fixed/rolling/unknown")
        if o.get("deadline_type")=="fixed" and not o.get("deadline"):errs.append(f"{i}: fixed deadline_type needs a deadline")
        if o.get("deadline") and o.get("deadline_type") not in(None,"fixed"):errs.append(f"{i}: a deadline date needs deadline_type fixed")
        for k in("age_min","age_max"):
            if o.get(k) is not None and not isinstance(o[k],int):errs.append(f"{i}: {k} must be a whole number or null")
        for k in("country","education_levels"):
            if o.get(k) is not None and not(isinstance(o[k],list) and all(isinstance(x,str) for x in o[k])):errs.append(f"{i}: {k} must be a list of text or null")
        for b in o.get("benefits",[]):
            if not(b.get("confirmed") is True and b.get("type") in BEN and b.get("text") and str(b.get("source_url","")).startswith("https://")):errs.append(f"{i}: a benefit must be confirmed=true with a type, text and https source_url")
        if o.get("deadline") and not re.fullmatch(D,o["deadline"]):errs.append(f"{i}: deadline must be YYYY-MM-DD or null")
        if o.get("last_verified") and not re.fullmatch(D,o["last_verified"]):errs.append(f"{i}: last_verified must be YYYY-MM-DD")
        if not isinstance(o.get("needs_review",False),bool):errs.append(f"{i}: needs_review must be true/false")
        for p in o.get("proposed",[]):
            if p.get("status") not in("pending_review","accepted","rejected"):errs.append(f"{i}: bad proposal status")
        if i in seen:errs.append(f"{i}: duplicate id")
        seen.add(i)
    return errs
def build(data,out):
    L=json.loads(pathlib.Path(data).read_text(encoding="utf-8"));e=validate(L)
    if e:print("\n".join(e));return 1
    t=(R/"template.html").read_text(encoding="utf-8");j=json.dumps(L,ensure_ascii=False).replace("</","<\\/")
    assert t.count("/*LISTINGS*/[]")==1,"template marker missing"
    out=pathlib.Path(out);out.mkdir(parents=True,exist_ok=True);h=t.replace("/*LISTINGS*/[]",j)
    for n in("opportunity-os.html","index.html"):(out/n).write_text(h,encoding="utf-8")
    print(f"built {len(L)} listings into {out}");return 0
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--data",default=str(R/"data/listings.json"));a.add_argument("--out",default=str(R/"dist"));x=a.parse_args();sys.exit(build(x.data,x.out))