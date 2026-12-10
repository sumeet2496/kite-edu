# Rules for AI coding agents (Antigravity, Claude Code, Cursor, …)

Read `handover/README.md` and `handover/ARCHITECTURE.md` first.

## Never
- Never commit secrets. `.env` is gitignored; API keys, tokens and the vault key live only there. Before every commit run
  `git grep -nE 'AIza[0-9A-Za-z_-]{20,}'` — it must print nothing.
- Never store portal passwords, OTPs, full Aadhaar numbers (last 4 digits only) or bank details.
- Never make Kite submit forms, pay, solve captchas, or make counselling choices for a student. Autopilot only changes the
  student's own Kite data, reversibly, and never re-adds something the student removed.
- Never invent data: dates, cut-offs and eligibility must come from an official source and keep its `source_url`.
  Unconfirmed dates stay `confirmed=0` ("expected"). No seat guarantees, no fake testimonials, no essay writing.
- Don't ask students for category or PwD up front (sensitive): only on the form details.

## Always
- Run `.venv/bin/python -m unittest tests.test_kite` before committing; add a test for new behaviour.
- Schema changes: append to `MIGRATIONS` in `kite/db.py` (idempotent). New reference data: make it load on existing
  databases too (see `seed.seed_more()`).
- Keep the product one step at a time: later steps stay locked in `kite/flow.py` until earlier ones are done, and Autopilot
  acts only on reached steps.
- Web changes: check `web/app.js` parses, bump the cache name in `web/sw.js`, look at the page in a browser.
- Commit messages: short summary line, then what changed and why.
