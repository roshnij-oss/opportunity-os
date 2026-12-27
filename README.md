# OPPORTUNITY OS
Run from a clean checkout (Python 3.10+; Node 18+ only for the browser test):
- `python build.py` builds `dist/` (creates it). Validation fails the build on bad data.
- `python -m unittest discover -s pipeline -p "test_*.py" -v` pipeline + build tests (no internet needed).
- `npm install && npx playwright install chromium && npm run test:e2e` browser tests (builds its own fixture; never ships it).
- `bash tests/simulate_ci.sh` runs the workflow's steps from a fresh git clone (not GitHub itself).
- `python pipeline/refresh.py` checks sources (needs internet). Exit 0 ok, 1 some failed, 2 all failed, 3 error.
- Human review: `python pipeline/review.py accept|reject <id> <n> --by NAME`, `python pipeline/review.py confirm <id> --by NAME`.
Deployment: the workflow's `deploy` job (GitHub Pages) only runs when repo variable ENABLE_DEPLOY=true. Nothing deploys by default.
Verification freshness = last PERSON confirmation within 14 days. Automatic checks only flag problems; they never renew it.
Discovery: `python pipeline/discover.py` (catalogue in data/sources.json, none enabled by default; `--list` shows it, `--force` ignores check_frequency), review with `python pipeline/candidates.py`. See docs/SOURCES.md and docs/SCHEMA.md. Discovery never edits listings.json.
