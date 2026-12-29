import json,os,pathlib,subprocess,sys,tempfile,threading,unittest
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
os.environ['OOS_ALLOW_LOCAL_HTTP']='1'  # tests use a local http server
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent));import _paths
import discover
ROOT=_paths.R
FEED='<rss><channel><item><title>Alpha Coding Challenge</title><link>https://x.example/alpha</link></item><item><title>Beta Robotics Contest</title><link>https://x.example/beta</link></item></channel></rss>'
PAGES={"/rss":FEED,"/rss2":FEED,"/empty":"<rss><channel></channel></rss>","/bad":"<rss><item>","/nolist":json.dumps({"data":{}}),
 "/dis":FEED,"/unrev":FEED,"/denied":FEED,"/man":FEED,"/blocked-feed":FEED,"/robots.txt":"User-agent: *\nDisallow: /blocked-feed\n"}
HITS={}
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        HITS[s.path]=HITS.get(s.path,0)+1;b=PAGES.get(s.path);s.send_response(200 if b else 404);s.end_headers();s.wfile.write((b or "").encode())
    def log_message(*a):pass
srv=ThreadingHTTPServer(("127.0.0.1",0),H);B=f"http://127.0.0.1:{srv.server_port}";threading.Thread(target=srv.serve_forever,daemon=True).start()
T0=datetime(2026,12,22,tzinfo=timezone.utc)
def src(i,path="/rss",method="rss",**k):return {"id":i,"name":"Test "+i,"organisation":"Test Org","official_url":"https://example.invalid/","url":B+path,"categories":["Competitions"],"country":["IN"],"india_eligibility":"unknown","method":method,"update_frequency":"unknown","check_frequency":"always","enabled":True,"automation_permitted":"yes","terms_url":"https://example.invalid/terms","terms_summary":"test","terms_reviewed_by":"tester","terms_reviewed_on":"2026-12-01","rate_limit_seconds":0,**k}
LISTING={"id":"l1","title":"Existing","category":"Competitions","organiser":"o","source_name":"s","source_url":"https://s.example/l1","official_url":"https://o.example/l1","description":"d","eligibility":["e"],"mode":"Online","cost":"free","deadline":None,"last_verified":"2026-12-01","verification":"verified","needs_review":False}
def mk(sources):
    d=pathlib.Path(tempfile.mkdtemp());(d/"data").mkdir()
    for n,v in(("sources",{"sources":sources}),("listings",[LISTING]),("candidates",[])):(d/f"data/{n}.json").write_text(json.dumps(v))
    return d
def rd(d,n):return json.loads((d/"data"/n).read_text())
def mixed():
    return [src("m","/man",method="manual"),src("d","/dis",enabled=False),src("u","/unrev",automation_permitted="unreviewed",terms_reviewed_by=None),
            src("n","/denied",automation_permitted="no"),src("nd","/rss2",check_frequency="daily",status={"last_attempt":T0.isoformat(timespec="seconds")}),
            src("f","/rss"),src("z","/empty"),src("x","/missing"),src("p","/bad"),src("rb","/blocked-feed")]
def oc(rep):return {r["source"]:r["outcome"] for r in rep["results"]}
class T(unittest.TestCase):
    def go(s,d,now=T0+timedelta(hours=1),**k):k.setdefault("sleep",lambda x:None);return discover.run_with_report(d,now=now,**k)
    def test_every_outcome_is_reported_per_source(s):
        HITS.clear();d=mk(mixed());code,rep=s.go(d)
        s.assertEqual(oc(rep),{"m":"skipped_manual","d":"skipped_disabled","u":"skipped_permission_unreviewed","n":"skipped_permission_denied","nd":"skipped_not_due","f":"fetched_successfully","z":"no_new_candidates","x":"fetch_failed","p":"parse_failed","rb":"fetch_failed"})
        s.assertEqual(code,1)
    def test_summary_numbers(s):
        _,rep=s.go(mk(mixed()));m=rep["summary"]
        s.assertEqual((m["sources_registered"],m["eligible_to_run"],m["due_this_run"]),(10,6,5))
        s.assertEqual((m["source_url_requested"],m["fetch_succeeded"],m["fetch_failed"],m["parse_failed"]),(4,3,2,1))
        s.assertEqual((m["fetched_with_new_candidates"],m["fetched_zero_new_candidates"],m["new_candidates"]),(1,1,2))
        s.assertEqual(m["skipped"],{"skipped_manual":1,"skipped_disabled":1,"skipped_permission_unreviewed":1,"skipped_permission_denied":1,"skipped_not_due":1})
        s.assertEqual(sum(m["skipped"].values())+m["due_this_run"],m["sources_in_this_run"]);s.assertEqual(m["fetch_succeeded"],m["fetched_with_new_candidates"]+m["fetched_zero_new_candidates"]+m["parse_failed"])
    def test_script_success_is_not_the_same_as_a_source_being_fetched(s):
        code,rep=s.go(mk([src("m","/man",method="manual"),src("d","/dis",enabled=False)]));text=discover.format_report(rep)
        s.assertEqual(code,0);s.assertEqual(rep["summary"]["source_url_requested"],0);s.assertIn("NO source was contacted",text);s.assertIn("nothing was discovered",text)
    def test_successful_fetch_with_zero_candidates_is_reported_as_such(s):
        d=mk([src("z","/empty")]);code,rep=s.go(d);text=discover.format_report(rep);st=rd(d,"sources.json")["sources"][0]["status"]
        s.assertEqual((code,oc(rep)["z"]),(0,"no_new_candidates"));s.assertEqual(rep["results"][0]["items_parsed"],0);s.assertNotIn("NO source was contacted",text);s.assertIn("1 source(s) contacted",text)
        s.assertEqual((st["failures"],st["ok_count"],st["last_outcome"],st["health"]),(0,1,"no_new_candidates","healthy"));s.assertTrue(st["last_success"]);s.assertEqual(rd(d,"candidates.json"),[])
    def test_second_run_of_same_feed_finds_no_new_candidates(s):
        d=mk([src("f","/rss")]);_,r1=s.go(d);_,r2=s.go(d,now=T0+timedelta(hours=2))
        s.assertEqual((oc(r1)["f"],oc(r2)["f"]),("fetched_successfully","no_new_candidates"));s.assertEqual((r1["results"][0]["new"],r2["results"][0]["new"],r2["results"][0]["unchanged"]),(2,0,2))
    def test_parse_failure_is_a_failed_check_after_the_source_answered(s):
        for path,m in(("/bad",None),("/nolist","json_api")):
            d=mk([src("p",path,method=m or "rss",**({"mapping":{"items":"data.opps","title":"t","link":"l"}} if m else {}))]);code,rep=s.go(d);r=rep["results"][0];st=rd(d,"sources.json")["sources"][0]["status"]
            s.assertEqual((r["outcome"],r["requested"],r["response_received"],code),("parse_failed",True,True,2),path);s.assertEqual((st["failures"],st["health"]),(1,"degraded"));s.assertNotIn("last_success",st);s.assertEqual(rd(d,"candidates.json"),[])
            s.assertIn("parse",[json.loads(l).get("stage") for l in (d/"data/audit_log.jsonl").read_text().splitlines()])
    def test_fetch_failure_distinguishes_contacted_from_blocked_before_contact(s):
        HITS.clear();_,rep=s.go(mk([src("x","/missing"),src("rb","/blocked-feed")]));a,b=rep["results"]
        s.assertEqual((a["outcome"],a["requested"],a["response_received"]),("fetch_failed",True,False));s.assertEqual((b["outcome"],b["requested"]),("fetch_failed",False));s.assertIn("robots",b["error"]);s.assertNotIn("/blocked-feed",HITS)
        s.assertIn("source URL not contacted",discover.format_report(rep))
    def test_safety_rules_hold_in_a_mixed_run(s):
        HITS.clear();d=mk(mixed());before=(d/"data/listings.json").read_bytes();terms=lambda S:[{k:v for k,v in x.items() if k.startswith("terms_") or k in("enabled","automation_permitted")} for x in S["sources"]];t0=terms(rd(d,"sources.json"))
        s.go(d)
        for p in("/dis","/unrev","/denied","/man","/rss2"):s.assertNotIn(p,HITS,p+" was fetched but must not be")
        s.assertEqual((d/"data/listings.json").read_bytes(),before);s.assertEqual(terms(rd(d,"sources.json")),t0);s.assertTrue(all(c["status"] in("pending_review","duplicate","expired") for c in rd(d,"candidates.json")))
    def test_reviewer_name_alone_never_enables_a_source(s):
        HITS.clear();_,rep=s.go(mk([src("u","/unrev",automation_permitted="unreviewed",terms_reviewed_by="Asha"),src("n","/denied",automation_permitted="no",terms_reviewed_by="Asha")]))
        s.assertEqual(oc(rep),{"u":"skipped_permission_unreviewed","n":"skipped_permission_denied"});s.assertEqual(HITS,{})
    def test_only_filter_and_unknown_id(s):
        d=mk(mixed());_,rep=s.go(d,only="f");s.assertEqual([r["source"] for r in rep["results"]],["f"]);s.assertEqual((rep["summary"]["sources_registered"],rep["summary"]["sources_in_this_run"]),(10,1))
        with s.assertRaises(SystemExit):s.go(d,only="nope")
    def test_log_status_and_audit_record_the_run(s):
        d=mk(mixed());s.go(d);log=rd(d,"discovery_log.json");S={x["id"]:x["status"] for x in rd(d,"sources.json")["sources"]}
        s.assertEqual((log["summary"]["new_candidates"],len(log["results"])),(2,10));s.assertEqual(S["f"]["last_outcome"],"fetched_successfully");s.assertEqual(S["x"]["last_outcome"],"fetch_failed");s.assertEqual(S["d"]["last_outcome"],"skipped_disabled");s.assertNotIn("last_outcome",S["nd"])
        ev=[json.loads(l) for l in (d/"data/audit_log.jsonl").read_text().splitlines()];run_ev=[e for e in ev if e["event"]=="discovery_run"];s.assertEqual((len(run_ev),run_ev[0]["source_url_requested"]),(1,4))
    def test_cli_output_lists_every_source_and_a_clear_verdict(s):
        d=mk([src("m","/man",method="manual"),src("d","/dis",enabled=False)]);r=subprocess.run([sys.executable,str(ROOT/"pipeline/discover.py"),"--root",str(d)],capture_output=True,text=True)
        s.assertEqual(r.returncode,0);
        for k in("[skipped_manual] m","[skipped_disabled] d","Summary:","Sources registered:","NO source was contacted","Exit code 0: script finished OK"):s.assertIn(k,r.stdout,k)
        d2=mk([src("x","/missing")]);r2=subprocess.run([sys.executable,str(ROOT/"pipeline/discover.py"),"--root",str(d2)],capture_output=True,text=True)
        s.assertEqual(r2.returncode,2);s.assertIn("[fetch_failed] x",r2.stdout);s.assertIn("Exit code 2",r2.stdout);s.assertNotIn("NO source was contacted",r2.stdout)
    def test_cli_unknown_source_is_a_clear_error(s):
        r=subprocess.run([sys.executable,str(ROOT/"pipeline/discover.py"),"--root",str(mk([src("f")])),"--only","zzz"],capture_output=True,text=True);s.assertEqual(r.returncode,3);s.assertIn("no source with id 'zzz'",r.stdout)
if __name__=="__main__":unittest.main(verbosity=1)
