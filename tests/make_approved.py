#!/usr/bin/env python3
"""Test helper. Runs the REAL discovery -> human approval code against a local fake feed, then writes the resulting listings.json."""
import json,os,pathlib,shutil,sys,tempfile,threading
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,HTTPServer
os.environ["OOS_ALLOW_LOCAL_HTTP"]="1"
R=pathlib.Path(__file__).resolve().parent.parent;sys.path.insert(0,str(R/"pipeline"))
import candidates,discover
FEED='<rss><channel><item><title>TEST FIXTURE approved from candidate</title><link>https://example.invalid/approved</link><description>Test fixture. Not a real opportunity.</description></item></channel></rss>'
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        b=FEED if s.path=="/feed" else None;s.send_response(200 if b else 404);s.end_headers();s.wfile.write((b or "").encode())
    def log_message(*a):pass
srv=HTTPServer(("127.0.0.1",0),H);threading.Thread(target=srv.serve_forever,daemon=True).start()
d=pathlib.Path(tempfile.mkdtemp());(d/"data").mkdir();shutil.copy(R/"data/listings.json",d/"data/listings.json");(d/"data/candidates.json").write_text("[]")
(d/"data/sources.json").write_text(json.dumps({"sources":[{"id":"t","name":"Test feed","organisation":"Test Org","url":f"http://127.0.0.1:{srv.server_port}/feed","categories":["Competitions"],"country":["IN"],"method":"rss","enabled":True,"automation_permitted":"yes","terms_reviewed_by":"test","terms_url":"https://example.invalid/terms","rate_limit_seconds":0,"official_url":"https://example.invalid/","india_eligibility":"unknown","update_frequency":"unknown","check_frequency":"always","terms_summary":"test","terms_reviewed_on":"2026-12-01"}]}))
assert discover.run(d,sleep=lambda x:None)==0
c=json.loads((d/"data/candidates.json").read_text())[0]
candidates.approve(d,c["id"],"Test Reviewer",{"official_url":"https://example.invalid/official","eligibility":["Test rule"],"mode":"Online","cost":"free"})
shutil.copy(d/"data/listings.json",sys.argv[1]);print("wrote",sys.argv[1])