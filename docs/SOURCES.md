# The source catalogue (beginner steps)
`data/sources.json` lists every place we get opportunities from. See them all with `python pipeline/discover.py --list` (no internet needed). A source record needs:
id, name, organisation, official_url, categories[], country[], india_eligibility (yes/partial/no/unknown), method (rss/atom/json_api/manual), update_frequency (how often the source publishes), check_frequency (always/daily/weekly/monthly: how often WE check), automation_permitted (yes/no/unreviewed), terms_url. Fetching methods also need `url` (the feed or API address). Optional: parser, mapping, rate_limit_seconds, notes.
Rules the code enforces:
- A source is skipped unless `enabled` is true, `automation_permitted` is "yes", and `terms_reviewed_by` and `terms_reviewed_on` name a person and a date. "yes" or "no" also needs `terms_summary` (what the terms say, in your own words).
- `manual` sources are never fetched. They record pages a person checks by hand.
- A source is only fetched when due (`check_frequency`). `python pipeline/discover.py --force` ignores that.
- Each source records last_attempt, last_success, failures, health and a reliability count (successful checks out of attempts).
## Add a source
1. Find a feed or API from an organisation that allows automated access. Read its terms and robots.txt yourself.
2. Copy an entry in `data/sources.json`, fill every field, keep `enabled` false and `automation_permitted` "unreviewed" until you have read the terms. Then set "yes", add terms_summary, terms_reviewed_by and terms_reviewed_on, and set `enabled` to true.
3. If the feed is plain RSS/Atom you are done (method rss or atom). If it is an API or an odd page, write a parser: add `pipeline/parsers/mysource.py` with a function decorated `@parser("mysource")`, import it in `pipeline/parsers/__init__.py`, and set `"parser": "mysource"`. See `parsers/codeforces.py` for a 20-line example, and add a test.
4. `python pipeline/discover.py --only ID --force`, then `python pipeline/candidates.py list`.
5. Review: `python pipeline/candidates.py show ID`, open the official page yourself, write a small fill.json (category, official_url, eligibility, mode, cost + anything confirmed), then
   `python pipeline/candidates.py approve ID --by NAME --fill fill.json` (add `--verified` only if you checked every detail) or `... reject ID --by NAME --reason "why"`.
