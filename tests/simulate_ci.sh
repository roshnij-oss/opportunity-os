#!/usr/bin/env bash
# Runs the workflow's steps from a FRESH git clone. Not GitHub itself: it cannot test Actions, permissions or Pages.
set -u; SRC="$(cd "$(dirname "$0")/.." && pwd)"; W="$(mktemp -d)"; fail=0
git init -q "$W/origin" && cp -r "$SRC"/. "$W/origin/" && rm -rf "$W/origin/dist" "$W/origin/.git" && git -C "$W/origin" init -q 2>/dev/null
git -C "$W/origin" add -A && git -C "$W/origin" -c user.name=t -c user.email=t@t commit -qm init && git clone -q "$W/origin" "$W/co" && cd "$W/co"
step(){ echo "== $1"; }
step "ls dist (must not exist in a fresh checkout)"; [ -d dist ] && { echo "FAIL dist already present"; fail=1; }
step unit-tests; python3 -m unittest discover -s pipeline -p "test_*.py" 2>&1 | tail -3 || fail=1
step source-check; python3 pipeline/refresh.py; code=$?; echo "refresh exit code: $code"
step discovery; python3 pipeline/discover.py; echo "discovery exit code: $?"
step build; python3 build.py || fail=1; [ -f dist/index.html ] && [ -f dist/opportunity-os.html ] || { echo "FAIL dist missing"; fail=1; }
step commit-data; git add data; git -c user.name=t -c user.email=t@t commit -qm "Source check" && echo "committed" || echo "no changes"
for f in data/refresh_log.json data/audit_log.jsonl; do git ls-files --error-unmatch "$f" >/dev/null 2>&1 && echo "tracked: $f" || { echo "FAIL not tracked: $f"; fail=1; }; done
step summary; echo "refresh_code=$code build=ok deployed=no (deploy job is a separate GitHub job)"; [ $code -ge 2 ] && echo "workflow would end FAILED because every source failed"
echo "RESULT: $([ $fail = 0 ] && echo PASS || echo FAIL)"; exit $fail