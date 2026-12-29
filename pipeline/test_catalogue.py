import json,os,pathlib,subprocess,sys,tempfile,threading,unittest
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
os.environ['OOS_ALLOW_LOCAL_HTTP']='1'  # tests use a local http server
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent));import _paths
import discover,registry
from parsers import PARSERS
ROOT=_paths.R
CF=json.dumps({"status":"OK","result":[
 {"id":2001,"name":"Test Round A","type":"CF","phase":"BEFORE","frozen":False,"durationSeconds":7200,"startTimeSeconds":1798000000,"relativeTimeSeconds":-100},
 {"id":2000,"name":"Past Round","type":"CF","phase":"FINISHED","frozen":False,"durationSeconds":7200,"startTimeSeconds":1700000000},
 {"id":2002,"name":"No Start Time","type":"CF","phase":"BEFORE","durationSeconds":7200},
 {"id":2003,"name":"Test Round B","type":"ICPC","phase":"BEFORE","durationSeconds":9000,"startTimeSeconds":1798100000}]})
PAGES={"/cf":CF,"/cf-failed":json.dumps({"status":"FAILED","comment":"Call limit exceeded"}),"/rss":'<rss><channel><item><title>Beta Robotics Contest</title><link>https://x.example/beta</link></item></channel></rss>'}
HITS={}
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        HITS[s.path]=HITS.get(s.path,0)+1;b=PAGES.get(s.path);s.send_response(200 if b else 404);s.end_headers();s.wfile.write((b or "").encode())
    def log_message(*a):pass
srv=ThreadingHTTPServer(("127.0.0.1",0),H);B=f"http://127.0.0.1:{srv.server_port}";threading.Thread(target=srv.serve_forever,daemon=True).start()
T0=datetime(2026,12,22,tzinfo=timezone.utc)
def src(i="s1",path="/rss",method="rss",**k):return {"id":i,"name":"Test "+i,"organisation":"Test Org","official_url":"https://example.invalid/","url":B+path,"categories":["Competitions"],"country":["IN"],"india_eligibility":"unknown","method":method,"update_frequency":"unknown","check_frequency":"daily","enabled":True,"automation_permitted":"yes","terms_url":"https://example.invalid/terms","terms_summary":"test","terms_reviewed_by":"tester","terms_reviewed_on":"2026-12-01","rate_limit_seconds":0,**k}
def mk(sources):
    d=pathlib.Path(tempfile.mkdtemp());(d/"data").mkdir()
    for n,v in(("sources",{"sources":sources}),("listings",[]),("candidates",[])):(d/f"data/{n}.json").write_text(json.dumps(v))
    return d
def rd(d,n):return json.loads((d/"data"/n).read_text())
def errs(**k):return registry.validate_sources({"sources":[src(**k)]})
class T(unittest.TestCase):
    def go(s,d,now=T0,**k):k.setdefault("sleep",lambda x:None);return discover.run(d,now=now,**k)
    # catalogue validation
    def test_complete_source_is_valid(s):s.assertEqual(errs(),[])
    def test_missing_catalogue_fields_are_reported(s):
        e=registry.validate_sources({"sources":[{"id":"x","name":"n","method":"rss"}]})
        for k in("organisation","official_url","categories","country","india_eligibility","update_frequency","check_frequency","automation_permitted","terms_url"):s.assertTrue(any("missing "+k in x for x in e),k)
    def test_bad_enum_values_rejected(s):
        for k,v in(("check_frequency","hourly"),("update_frequency","often"),("india_eligibility","maybe"),("automation_permitted","probably")):s.assertTrue(errs(**{k:v}),k)
    def test_manual_source_needs_no_collection_url(s):
        x=src("m",method="manual");del x["url"];s.assertEqual(registry.validate_sources({"sources":[x]}),[])
    def test_json_api_needs_parser_or_mapping(s):
        s.assertTrue(any("needs a parser or mapping" in e for e in errs(method="json_api")));s.assertEqual(errs(method="json_api",parser="codeforces_contests"),[])
    def test_unknown_parser_rejected(s):s.assertTrue(any("unknown parser" in e for e in errs(method="json_api",parser="nope")))
    def test_permission_needs_terms_summary_and_reviewer_date(s):
        x=src();[x.pop(k) for k in("terms_summary","terms_reviewed_on","terms_reviewed_by")];e=registry.validate_sources({"sources":[x]})
        for k in("terms_summary","terms_reviewed_by","terms_reviewed_on"):s.assertTrue(any(k in y for y in e),k)
    def test_real_catalogue_is_complete_and_safe(s):
        S=json.loads((ROOT/"data/sources.json").read_text());s.assertEqual(registry.validate_sources(S),[]);s.assertGreaterEqual(len(S["sources"]),1)
        for x in S["sources"]:s.assertTrue(not x.get("enabled") or registry.runnable(x),x["id"]+" is enabled without a reviewed terms entry")
    # parser plug-in: Codeforces
    def test_codeforces_parser_keeps_only_upcoming_with_start_time(s):
        it=PARSERS["codeforces_contests"](CF,{});s.assertEqual([i["title"] for i in it],["Test Round A","Test Round B"])
        a=it[0];s.assertEqual((a["link"],a["deadline"]),("https://codeforces.com/contest/2001",None));s.assertIn("Starts 2026-12-23T04:26Z",a["description"]);s.assertIn("lasts 2 hours",a["description"]);s.assertIn("type ICPC",it[1]["description"]);s.assertIn("2.5 hours",it[1]["description"])
    def test_codeforces_failed_status_is_an_error(s):
        with s.assertRaises(ValueError):PARSERS["codeforces_contests"](PAGES["/cf-failed"],{})
    def test_parser_flows_through_discovery_without_inventing_data(s):
        d=mk([src("cf","/cf","json_api",parser="codeforces_contests")]);s.assertEqual(s.go(d),0);C=rd(d,"candidates.json")
        s.assertEqual(sorted(c["title"] for c in C),["Test Round A","Test Round B"]);s.assertTrue(all(c["status"]=="pending_review" and c["deadline"] is None and c["category"]=="Competitions" for c in C));s.assertEqual(rd(d,"listings.json"),[])
    def test_failed_api_status_marks_source_failed(s):
        d=mk([src("cf","/cf-failed","json_api",parser="codeforces_contests")]);s.assertEqual(s.go(d),2);st=rd(d,"sources.json")["sources"][0]["status"];s.assertIn("FAILED",st["error"]);s.assertEqual(rd(d,"candidates.json"),[])
    # check frequency, reliability, manual sources
    def test_not_due_source_is_not_fetched_until_due_or_forced(s):
        d=mk([src()]);HITS.clear();s.go(d);n=HITS["/rss"]
        s.go(d,now=T0+timedelta(hours=1));s.assertEqual(HITS["/rss"],n);s.assertEqual(rd(d,"discovery_log.json")["results"][0]["outcome"],"skipped_not_due")
        s.go(d,now=T0+timedelta(hours=1),force=True);s.assertEqual(HITS["/rss"],n+1)
        s.go(d,now=T0+timedelta(hours=1+21));s.assertEqual(HITS["/rss"],n+2)
    def test_weekly_source_waits_longer(s):
        d=mk([src(check_frequency="weekly")]);HITS.clear();s.go(d);s.go(d,now=T0+timedelta(days=3));s.assertEqual(HITS["/rss"],1);s.go(d,now=T0+timedelta(days=7));s.assertEqual(HITS["/rss"],2)
    def test_reliability_counters(s):
        d=mk([src(check_frequency="always")]);s.go(d);s.go(d);x=rd(d,"sources.json");x["sources"][0]["url"]=B+"/missing";(d/"data/sources.json").write_text(json.dumps(x));s.go(d)
        st=rd(d,"sources.json")["sources"][0]["status"];s.assertEqual((st["checks"],st["ok_count"]),(3,2));s.assertEqual(registry.describe(rd(d,"sources.json")["sources"][0])["reliability"],"2/3 ok")
    def test_not_due_checks_do_not_count_as_attempts(s):
        d=mk([src()]);s.go(d);s.go(d,now=T0+timedelta(hours=1));s.assertEqual(rd(d,"sources.json")["sources"][0]["status"]["checks"],1)
    def test_manual_source_is_never_fetched(s):
        x=src("m",method="manual");x["url"]=B+"/rss";HITS.clear();d=mk([x]);s.assertEqual(s.go(d),0);s.assertEqual(HITS,{});st=rd(d,"sources.json")["sources"][0]["status"];s.assertEqual(st["health"],"manual_only")
    def test_list_command_needs_no_network_and_flags_problems(s):
        d=mk([src(),{"id":"bad","name":"n"}]);r=subprocess.run([sys.executable,str(ROOT/"pipeline/discover.py"),"--list","--root",str(d)],capture_output=True,text=True)
        s.assertEqual(r.returncode,1);s.assertIn("Test s1",r.stdout);s.assertIn("bad: INCOMPLETE",r.stdout);s.assertIn("missing organisation",r.stdout)
        ok=subprocess.run([sys.executable,str(ROOT/"pipeline/discover.py"),"--list"],capture_output=True,text=True,cwd=str(ROOT));s.assertEqual(ok.returncode,0);s.assertIn("0 runnable",ok.stdout)
if __name__=="__main__":unittest.main(verbosity=1)
