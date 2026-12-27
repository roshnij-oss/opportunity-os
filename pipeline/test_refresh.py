import json,pathlib,shutil,subprocess,sys,tempfile,threading,time,unittest
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=pathlib.Path(__file__).resolve().parent.parent;sys.path[:0]=[str(ROOT/"pipeline"),str(ROOT)]
import refresh,build,review
PAGES={"/same":"<p>stable</p>","/chg":"<p>v1</p>","/dl":"<p>Applications close 15 April 2027.</p>","/dlbad":"<p>Applications close 15 April 1999.</p>","/rss":'<rss><channel><item><title>New Fest</title><link>https://x.example/fest?utm_source=a</link></item><item><title>Dup</title><link>https://x.example/fest/</link></item><item><title>Known</title><link>https://s.example/known</link></item><item><title>Insecure</title><link>http://x.example/a</link></item></channel></rss>',"/robots.txt":"User-agent: *\nDisallow: /blocked\n","/blocked":"nope","/bad.xml":"<rss><item>"}
HITS={}
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        HITS[s.path]=HITS.get(s.path,0)+1
        if s.path=="/slow":time.sleep(2)
        if s.path=="/flaky" and HITS[s.path]==1:s.send_response(503);s.end_headers();return
        if s.path=="/big":b="x"*50
        else:b=PAGES.get(s.path,"ok" if s.path=="/flaky" else None)
        s.send_response(200 if b is not None else 404);s.end_headers();s.wfile.write((b or "").encode())
    def log_message(*a):pass
srv=ThreadingHTTPServer(("127.0.0.1",0),H);B=f"http://127.0.0.1:{srv.server_port}";threading.Thread(target=srv.serve_forever,daemon=True).start()
NOW=datetime(2026,12,22,tzinfo=timezone.utc);ok=lambda u:True
def L(i,path,**w):return {"id":i,"source_url":"https://s.example/"+i,"official_url":"https://s.example/"+i,"deadline":"2027-01-01","verification":"verified","last_verified":"2026-12-01","watch":{"url":B+path,**w},"check":{}}
def mk(ls,feeds=()):
    d=pathlib.Path(tempfile.mkdtemp());(d/"data").mkdir();(d/"data/listings.json").write_text(json.dumps(ls));(d/"data/sources.json").write_text(json.dumps({"feeds":list(feeds)}));return d
def rd(d,n):return json.loads((d/"data"/n).read_text())
def audit(d):return [json.loads(x) for x in (d/"data/audit_log.jsonl").read_text().splitlines()]
class T(unittest.TestCase):
    def go(s,d,**k):k.setdefault("ok",ok);k.setdefault("now",NOW);return refresh.run(d,**k),rd(d,"listings.json")
    def test_success_records_baseline_not_confirmation(s):
        d=mk([L("a","/same")]);c,l=s.go(d);k=l[0]["check"];s.assertEqual((c,k["result"]),(0,"ok"));s.assertTrue(k["last_success"]);s.assertNotIn("last_unchanged_at",k);s.assertEqual(l[0]["last_verified"],"2026-12-01")
    def test_second_unchanged_run_records_unchanged(s):
        d=mk([L("a","/same")]);s.go(d);_,l=s.go(d);s.assertIn("last_unchanged_at",l[0]["check"]);s.assertFalse(l[0].get("needs_review"))
    def test_change_flags_review_keeps_data(s):
        d=mk([L("a","/chg")]);s.go(d);PAGES["/chg"]="<p>v2</p>";_,l=s.go(d);PAGES["/chg"]="<p>v1</p>"
        s.assertTrue(l[0]["needs_review"]);s.assertEqual((l[0]["deadline"],l[0]["last_verified"]),("2027-01-01","2026-12-01"));s.assertIn("content_changed",[e["event"] for e in audit(d)])
    def test_unreachable_never_success_and_exit_code(s):
        d=mk([L("a","/missing")]);c,l=s.go(d);k=l[0]["check"];s.assertEqual((c,k["result"]),(2,"unreachable"));s.assertNotIn("last_success",k);s.assertTrue(k["last_attempt"])
    def test_partial_failure_exit_1(s):
        c,_=s.go(mk([L("a","/same"),L("b","/missing")]));s.assertEqual(c,1)
    def test_failure_preserves_previous_success(s):
        d=mk([L("a","/same")]);_,l=s.go(d);t=l[0]["check"]["last_success"];x=rd(d,"listings.json");x[0]["watch"]["url"]=B+"/missing";(d/"data/listings.json").write_text(json.dumps(x));_,l=s.go(d,now=datetime(2026,12,25,tzinfo=timezone.utc))
        s.assertEqual(l[0]["check"]["last_success"],t);s.assertNotEqual(l[0]["check"]["last_attempt"],t)
    def test_three_failures_flag_review(s):
        d=mk([L("a","/missing")])
        for _ in range(3):_,l=s.go(d)
        s.assertTrue(l[0]["needs_review"])
    def test_timeout_is_unreachable(s):
        d=mk([L("a","/slow")]);c,l=s.go(d,get=lambda u:refresh.fetch(u,timeout=0.4,tries=1));s.assertEqual(l[0]["check"]["result"],"unreachable")
    def test_5xx_retried_once_then_ok(s):
        HITS.clear();s.assertEqual(refresh.fetch(B+"/flaky",tries=2,sleep=lambda x:None),"ok");s.assertEqual(HITS["/flaky"],2)
    def test_404_not_retried(s):
        HITS.clear();
        with s.assertRaises(refresh.FetchError):refresh.fetch(B+"/nope",tries=3,sleep=lambda x:None)
        s.assertEqual(HITS["/nope"],1)
    def test_non_http_scheme_rejected(s):
        with s.assertRaises(refresh.FetchError):refresh.fetch("file:///etc/passwd")
    def test_oversize_rejected(s):
        old=refresh.MAX;refresh.MAX=10
        try:
            with s.assertRaises(refresh.FetchError):refresh.fetch(B+"/big")
        finally:refresh.MAX=old
    def test_robots_disallow(s):
        c,l=s.go(mk([L("a","/blocked")]),ok=refresh.allowed);s.assertIn("robots",l[0]["check"]["error"])
    def test_robots_unreadable_blocks(s):
        def bad(u):raise refresh.FetchError("boom")
        s.assertEqual(s.go(mk([L("a","/same")]),ok=lambda u:refresh.allowed(u,get=bad))[1][0]["check"]["result"],"unreachable")
    def test_deadline_is_proposed_never_applied(s):
        d=mk([L("a","/dl",deadline_regex=r"close (\d+ \w+ \d{4})")]);_,l=s.go(d);p=l[0]["proposed"][0]
        s.assertEqual((l[0]["deadline"],p["proposed"],p["status"],l[0]["needs_review"]),("2027-01-01","2027-04-15","pending_review",True));s.go(d);s.assertEqual(len(rd(d,"listings.json")[0]["proposed"]),1)
    def test_implausible_or_unmatched_deadline_ignored(s):
        for path in("/dlbad","/same"):
            _,l=s.go(mk([L("a",path,deadline_regex=r"close (\d+ \w+ \d{4})")]));s.assertNotIn("proposed",l[0])
    def test_audit_log_appends(s):
        d=mk([L("a","/same")]);s.go(d);n=len(audit(d));s.go(d);s.assertGreater(len(audit(d)),n)
    def test_review_accept_keeps_history(s):
        d=mk([L("a","/dl",deadline_regex=r"close (\d+ \w+ \d{4})")]);s.go(d);review.review(d,"accept","a",0,"Asha",NOW);o=rd(d,"listings.json")[0]
        s.assertEqual((o["deadline"],o["history"][0]["old"],o["history"][0]["by"],o["proposed"][0]["status"]),("2027-04-15","2027-01-01","Asha","accepted"));s.assertEqual(audit(d)[-1]["event"],"review_accept")
    def test_review_reject_and_confirm(s):
        d=mk([L("a","/dl",deadline_regex=r"close (\d+ \w+ \d{4})")]);s.go(d);review.review(d,"reject","a",0,"Asha",NOW);o=rd(d,"listings.json")[0];s.assertEqual((o["deadline"],o["proposed"][0]["status"]),("2027-01-01","rejected"))
        review.review(d,"confirm","a",0,"Asha",NOW);o=rd(d,"listings.json")[0];s.assertEqual((o["needs_review"],o["last_verified"]),(False,"2026-12-22"))
    def test_review_requires_name(s):
        with s.assertRaises(SystemExit):review.review(mk([L("a","/same")]),"confirm","a",0,"",NOW)
    def test_validator(s):
        bad={"id":"x","title":"t","category":"Competitions","organiser":"o","source_name":"s","source_url":"http://x","official_url":"","description":"d","eligibility":["e"],"mode":"Online","cost":"free","last_verified":"2026-12-22","verification":"verified"}
        e=build.validate([bad]);s.assertTrue(any("official_url" in x for x in e) and any("must be https" in x for x in e))
    def test_real_data_valid(s):s.assertEqual(build.validate(json.loads((ROOT/"data/listings.json").read_text())),[])
    def test_build_from_clean_copy_creates_dist_and_excludes_candidates(s):
        t=pathlib.Path(tempfile.mkdtemp())/"p";shutil.copytree(ROOT,t,ignore=shutil.ignore_patterns("dist",".git","__pycache__","node_modules"));s.assertFalse((t/"dist").exists())
        (t/"data/candidates.json").write_text(json.dumps([{"title":"SECRET-CANDIDATE","link":"https://c.example/x","status":"pending_review"}]))
        r=subprocess.run([sys.executable,"build.py"],cwd=t,capture_output=True,text=True);s.assertEqual(r.returncode,0,r.stderr)
        h=(t/"dist/index.html").read_text(encoding="utf-8");s.assertTrue((t/"dist/opportunity-os.html").exists());s.assertNotIn("SECRET-CANDIDATE",h);s.assertIn("GitHub Student Developer Pack",h)
    def test_build_fails_on_invalid_data(s):
        d=mk([{"id":"x"}]);s.assertEqual(build.build(d/"data/listings.json",d/"out"),1);s.assertFalse((d/"out").exists())
if __name__=="__main__":unittest.main(verbosity=1)