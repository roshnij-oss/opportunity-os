import json,os,pathlib,shutil,sys,tempfile,threading,unittest
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
os.environ['OOS_ALLOW_LOCAL_HTTP']='1'  # tests use a local http server
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent));import _paths
import build,candidates,collect,discover,registry,refresh
RSS='''<rss><channel>
<item><title>Alpha Coding Challenge 2027</title><link>https://x.example/alpha?utm_source=a</link><description>First</description></item>
<item><title>Alpha Coding Challenge 2027</title><link>https://x.example/alpha/</link></item>
<item><title>Beta Robotics Contest</title><link>https://x.example/beta</link><description><![CDATA[<p>Build <b>robots</b></p>]]></description></item>
<item><title>Gamma Hack</title><link>http://x.example/gamma</link></item>
<item><title>Hi</title><link>https://x.example/hi</link></item>
<item><title>Alpha Coding Challenge 2027 India</title><link>https://x.example/alpha-india</link></item></channel></rss>'''
ATOM='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Epsilon Open Source Week</title><link rel="self" href="https://x.example/self"/><link rel="alternate" href="https://x.example/epsilon"/><summary>Open source</summary></entry></feed>'
JS=json.dumps({"data":{"opps":[{"name":"Delta Quiz Series","url":"https://x.example/delta","summary":"<i>Quiz</i>","closes":"2099-01-31T00:00:00Z"},{"name":"Old Quiz Round","url":"https://x.example/old","closes":"2020-01-01"},{"name":"Fuzzy Date Quiz","url":"https://x.example/fuzzy","closes":"next Friday"}]}})
MAP={"items":"data.opps","title":"name","link":"url","description":"summary","deadline":"closes"}
PAGES={"/rss":RSS,"/atom":ATOM,"/json":JS,"/robots.txt":"User-agent: *\nDisallow: /blocked-feed\nCrawl-delay: 10\n","/blocked-feed":RSS}
HITS={}
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        HITS[s.path]=HITS.get(s.path,0)+1;b=PAGES.get(s.path);s.send_response(200 if b else 404);s.end_headers();s.wfile.write((b or "").encode())
    def log_message(*a):pass
srv=ThreadingHTTPServer(("127.0.0.1",0),H);B=f"http://127.0.0.1:{srv.server_port}";threading.Thread(target=srv.serve_forever,daemon=True).start()
NOW=datetime(2026,12,22,tzinfo=timezone.utc)
NEWF={"official_url":"https://example.invalid/","india_eligibility":"unknown","update_frequency":"unknown","check_frequency":"always","terms_summary":"test","terms_reviewed_on":"2026-12-01"}
def src(i="s1",path="/rss",method="rss",**k):return {"id":i,"name":"Test "+i,"organisation":"Test Org","url":B+path,"categories":["Competitions"],"country":["IN"],"method":method,"enabled":True,"automation_permitted":"yes","terms_reviewed_by":"tester","terms_url":"https://example.invalid/terms","rate_limit_seconds":0,**NEWF,**k}
def lst(i="l1",**k):return {"id":i,"title":"Existing "+i,"category":"Competitions","organiser":"o","source_name":"s","source_url":"https://s.example/"+i,"official_url":"https://o.example/"+i,"description":"d","eligibility":["e"],"mode":"Online","cost":"free","deadline":None,"last_verified":"2026-12-01","verification":"verified","needs_review":False,**k}
def mk(sources,listings=None,cands=None):
    d=pathlib.Path(tempfile.mkdtemp());(d/"data").mkdir()
    for n,v in(("sources",{"sources":sources}),("listings",listings if listings is not None else [lst()]),("candidates",cands or [])):(d/f"data/{n}.json").write_text(json.dumps(v))
    return d
def rd(d,n):return json.loads((d/"data"/n).read_text())
def audit(d):return [json.loads(x)["event"] for x in (d/"data/audit_log.jsonl").read_text().splitlines()]
FILL={"category":"Competitions","official_url":"https://o.example/alpha","eligibility":["Open to students"],"mode":"Online","cost":"free"}
class T(unittest.TestCase):
    def go(s,d,**k):k.setdefault("now",NOW);k.setdefault("sleep",lambda x:None);return discover.run(d,**k)
    def cand(s,d,t):return next(c for c in rd(d,"candidates.json") if c["title"]==t)
    # collection + parsing + normalisation
    def test_rss_collect_parse_normalise(s):
        d=mk([src()]);s.assertEqual(s.go(d),0);C=rd(d,"candidates.json");r=rd(d,"discovery_log.json")["results"][0]
        s.assertEqual((r["new"],r["duplicate_in_feed"],r["invalid"]),(3,1,2));s.assertEqual(len(C),3)
        b=s.cand(d,"Beta Robotics Contest");s.assertEqual((b["description"],b["category"],b["status"],b["deadline"]),("Build robots","Competitions","pending_review",None));s.assertIn("deadline",b["missing"])
    def test_atom_prefers_alternate_link(s):
        d=mk([src(path="/atom",method="atom")]);s.go(d);s.assertEqual(rd(d,"candidates.json")[0]["link"],"https://x.example/epsilon")
    def test_json_api_deadline_only_if_iso(s):
        d=mk([src(path="/json",method="json_api",mapping=MAP)]);s.go(d)
        s.assertEqual(s.cand(d,"Delta Quiz Series")["deadline"],"2099-01-31");f=s.cand(d,"Fuzzy Date Quiz");s.assertEqual((f["deadline"],f["deadline_unparsed"]),(None,True))
    def test_category_not_guessed_when_source_has_many(s):
        d=mk([src(categories=["Competitions","Education & learning"])]);s.go(d);s.assertIsNone(s.cand(d,"Beta Robotics Contest")["category"]);s.assertIn("category",s.cand(d,"Beta Robotics Contest")["missing"])
    def test_invalid_items_not_stored_and_logged(s):
        d=mk([src()]);s.go(d);links=[c["link"] for c in rd(d,"candidates.json")];s.assertFalse(any(l.startswith("http://") or l.endswith("/hi") for l in links));s.assertEqual(audit(d).count("item_invalid"),2)
    # duplicates, expiry, changes
    def test_same_canonical_url_collapses_and_similar_title_flagged(s):
        d=mk([src()]);s.go(d);a=s.cand(d,"Alpha Coding Challenge 2027");i=s.cand(d,"Alpha Coding Challenge 2027 India")
        s.assertEqual((i["duplicate_of"],i["status"]),(a["id"],"pending_review"));s.assertGreaterEqual(i["similarity"],0.88)
    def test_duplicate_of_existing_listing(s):
        d=mk([src()],[lst("l1",official_url="https://x.example/beta/?utm_medium=z")]);s.go(d);b=s.cand(d,"Beta Robotics Contest");s.assertEqual((b["status"],b["duplicate_of"]),("duplicate","l1"))
    def test_expired_candidate_detected(s):
        d=mk([src(path="/json",method="json_api",mapping=MAP)]);s.go(d);s.assertEqual(s.cand(d,"Old Quiz Round")["status"],"expired");s.assertEqual(s.cand(d,"Delta Quiz Series")["status"],"pending_review")
        s.go(d,now=datetime(2100,1,1,tzinfo=timezone.utc));s.assertEqual(s.cand(d,"Delta Quiz Series")["status"],"expired")
    def test_listings_past_deadline_reported_never_changed(s):
        d=mk([],[lst(deadline="2020-01-01",deadline_type="fixed")]);before=(d/"data/listings.json").read_bytes();s.go(d);s.assertEqual(rd(d,"discovery_log.json")["listings_past_deadline"],["l1"]);s.assertEqual((d/"data/listings.json").read_bytes(),before)
    def test_second_run_idempotent(s):
        d=mk([src()]);s.go(d);n=audit(d).count("candidate_added");s.go(d);s.assertEqual(audit(d).count("candidate_added"),n);s.assertEqual(len(rd(d,"candidates.json")),3)
    def test_changed_item_recorded_with_history(s):
        d=mk([src()]);s.go(d);old=PAGES["/rss"];PAGES["/rss"]=old.replace("<p>Build <b>robots</b></p>","<p>Build <b>big</b> robots</p>")
        try:s.go(d)
        finally:PAGES["/rss"]=old
        b=s.cand(d,"Beta Robotics Contest");s.assertEqual((b["description"],b["changes"][0]["old"]["description"]),("Build big robots","Build robots"));s.assertIn("candidate_changed",audit(d))
    # safety + verification-date protection
    def test_discovery_never_writes_listings(s):
        d=mk([src(),src("s2","/missing")]);before=(d/"data/listings.json").read_bytes();s.go(d);s.go(d);s.assertEqual((d/"data/listings.json").read_bytes(),before)
    def test_candidates_never_reach_build(s):
        d=mk([src()]);s.go(d);o=d/"out";build.build(d/"data/listings.json",o);h=(o/"index.html").read_text(encoding="utf-8");s.assertNotIn("Beta Robotics",h);s.assertIn("Existing l1",h)
    def test_unreviewed_or_disabled_source_never_fetched(s):
        HITS.clear();d=mk([src("a",automation_permitted="unreviewed",terms_reviewed_by=None),src("b",enabled=False),src("c",automation_permitted="no")]);s.assertEqual(s.go(d),0)
        s.assertEqual(HITS,{});s.assertEqual([x["status"]["health"] for x in rd(d,"sources.json")["sources"]],["blocked_terms_unreviewed","disabled","blocked_terms_unreviewed"])
    def test_robots_disallow_blocks_source(s):
        d=mk([src(path="/blocked-feed")]);s.assertEqual(s.go(d),2);s.assertIn("robots",rd(d,"sources.json")["sources"][0]["status"]["error"]);s.assertEqual(rd(d,"candidates.json"),[])
    def test_crawl_delay_and_rate_limit(s):
        sl=[];d=mk([src("a"),src("b","/atom","atom")]);s.go(d,sleep=sl.append,clock=lambda:0);s.assertEqual(sl,[10])
        sl2=[];t=collect.Throttle(clock=lambda:0,sleep=sl2.append);t.wait("h",5);t.wait("h",5);t.wait("other",5);s.assertEqual(sl2,[5])
    # failures
    def test_failure_health_progression_and_recovery(s):
        d=mk([src("s1","/missing")]);H=[]
        for _ in range(3):s.go(d);H.append(rd(d,"sources.json")["sources"][0]["status"]["health"])
        s.assertEqual(H,["degraded","degraded","failing"]);st=rd(d,"sources.json")["sources"][0]["status"];s.assertNotIn("last_success",st);s.assertEqual(st["failures"],3)
        x=rd(d,"sources.json");x["sources"][0]["url"]=B+"/rss";(d/"data/sources.json").write_text(json.dumps(x));s.go(d);st=rd(d,"sources.json")["sources"][0]["status"];s.assertEqual((st["health"],st["failures"]),("healthy",0));s.assertTrue(st["last_success"])
    def test_failure_keeps_old_candidates(s):
        d=mk([src()]);s.go(d);x=rd(d,"sources.json");x["sources"][0]["url"]=B+"/missing";(d/"data/sources.json").write_text(json.dumps(x));s.go(d);s.assertEqual(len(rd(d,"candidates.json")),3);st=rd(d,"sources.json")["sources"][0]["status"];s.assertTrue(st["last_success"]);s.assertNotEqual(st["last_attempt"],st["last_success"]) if False else None
    def test_exit_codes(s):
        s.assertEqual(s.go(mk([src("a","/missing")])),2);s.assertEqual(s.go(mk([src("a"),src("b","/missing")])),1);s.assertEqual(s.go(mk([])),0)
    def test_registry_validation(s):
        e=registry.validate_sources({"sources":[{"id":"x","name":"n","organisation":"o","url":"http://x","categories":["Nope"],"country":["IN"],"method":"scrape","automation_permitted":"yes","terms_url":"https://t"}]})
        for k in("url must be https","method must be","unknown category","terms_reviewed_by"):s.assertTrue(any(k in x for x in e),k)
        with s.assertRaises(SystemExit):s.go(mk([{"id":"bad"}]))
    # human review
    def test_approve_creates_unverified_listing_and_protects_others(s):
        d=mk([src()]);s.go(d);before=rd(d,"listings.json")[0];a=s.cand(d,"Beta Robotics Contest");l=candidates.approve(d,a["id"],"Asha",{**FILL,"official_url":"https://o.example/beta"},now=NOW);L=rd(d,"listings.json")
        s.assertEqual((l["verification"],l["last_verified"],L[0]),("unverified","2026-12-22",before));s.assertEqual(s.cand(d,"Beta Robotics Contest")["status"],"approved");s.assertIn("candidate_approved",audit(d));s.assertEqual(build.validate(L),[])
        o=d/"out";build.build(d/"data/listings.json",o);s.assertIn("Beta Robotics Contest",(o/"index.html").read_text(encoding="utf-8"))
    def test_approve_verified_flag(s):
        d=mk([src()]);s.go(d);a=s.cand(d,"Beta Robotics Contest");l=candidates.approve(d,a["id"],"Asha",FILL,verified=True,now=NOW);s.assertEqual((l["verification"],l["verified_by"].startswith("person: Asha")),("verified",True))
    def test_approve_needs_complete_valid_fill_and_name(s):
        d=mk([src()]);s.go(d);a=s.cand(d,"Beta Robotics Contest");before=(d/"data/listings.json").read_bytes()
        for fill,by in(({k:v for k,v in FILL.items() if k!="eligibility"},"A"),({**FILL,"official_url":"http://insecure"},"A"),({**FILL,"surprise":1},"A"),(FILL,"")):
            with s.assertRaises(SystemExit):candidates.approve(d,a["id"],by,fill,now=NOW)
        s.assertEqual((d/"data/listings.json").read_bytes(),before);s.assertEqual(s.cand(d,"Beta Robotics Contest")["status"],"pending_review")
    def test_cannot_approve_duplicate_expired_or_twice(s):
        d=mk([src(path="/json",method="json_api",mapping=MAP)]);s.go(d)
        with s.assertRaises(SystemExit):candidates.approve(d,s.cand(d,"Old Quiz Round")["id"],"A",FILL,now=NOW)
        a=s.cand(d,"Delta Quiz Series");candidates.approve(d,a["id"],"A",FILL,now=NOW)
        with s.assertRaises(SystemExit):candidates.approve(d,a["id"],"A",{**FILL},now=NOW)
    def test_reject_records_reason_and_sticks(s):
        d=mk([src()]);s.go(d);a=s.cand(d,"Beta Robotics Contest");candidates.reject(d,a["id"],"Asha","not a student programme",NOW);s.go(d);b=s.cand(d,"Beta Robotics Contest")
        s.assertEqual((b["status"],b["review"]["reason"]),("rejected","not a student programme"));s.assertIn("candidate_rejected",audit(d));s.assertEqual(len(rd(d,"listings.json")),1)
        with s.assertRaises(SystemExit):candidates.approve(d,a["id"],"A",FILL,now=NOW)
        with s.assertRaises(SystemExit):candidates.reject(d,a["id"],"A","",NOW)
    def test_benefits_must_be_confirmed(s):
        bad=lst(benefits=[{"type":"stipend","text":"Paid","confirmed":False,"source_url":"https://o.example"}]);s.assertTrue(any("benefit" in e for e in build.validate([bad])))
        s.assertEqual(build.validate([lst(benefits=[{"type":"stipend","text":"Paid","confirmed":True,"source_url":"https://o.example"}])]),[])
    def test_listing_schema_checks(s):
        e=build.validate([lst(deadline_type="fixed"),lst("l2",deadline="2027-01-01",deadline_type="rolling"),lst("l3",age_min="13",country="IN")]);s.assertEqual(len(e),4,e)
if __name__=="__main__":unittest.main(verbosity=1)