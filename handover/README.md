# Kite — handover

Start here. This folder is everything you (or an AI agent in Antigravity, Cursor, Claude Code…) need to pick up Kite.

| File | What it's for |
|---|---|
| `README.md` (this) | What Kite is, how to run it, test it and ship it |
| `ARCHITECTURE.md` | How the code is organised, the data model and the agent design |
| `NEXT_STEPS.md` | What's done, what's half-done, known gaps and ideas, in priority order |
| `../AGENTS.md` | Rules for AI coding agents working in this repo (read before changing code) |
| `../README.md` | Product README with data sources and feature notes |

## What Kite is

A free, agentic admissions companion for Indian students, **from Class 10 to college**. A student signs up in 3 steps
and Kite takes them one step at a time:

> interests → shortlist courses → Kite builds the college list and tracks the entrance exams those colleges need →
> one combined study plan → documents → forms → exam day → results → counselling

Kite's **Autopilot** agent keeps acting in the background: tracks exams, builds/updates the college list, makes and
rebalances the study plan from mock scores, chases document deadlines, raises a **Plan B** when mocks fall short close to
the exam, drafts the counselling choice list after results. It never submits forms, pays, or decides for the student.

Everything shown (dates, cut-offs, eligibility) comes from Kite's own database with a link to the official source.
Gemini is optional and only rephrases chat replies.

## Run it locally (Mac / Linux)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
KITE_DB=data/kite.db .venv/bin/uvicorn kite.app:app --port 8000
```

Open http://localhost:8000. The first start seeds the database (exams, colleges, ~32k official cut-offs) — give it a minute.
`data/` is gitignored: each machine has its own local test database. Use `KITE_DB=data/preview.db` for a throwaway one.

Useful local flags: `KITE_SCHEDULER=off` (no background reminder thread), `KITE_EXPERTS=on` (switch the counsellor desk on).

## Test it

```bash
.venv/bin/python -m unittest tests.test_kite        # 37 tests, ~10 s, uses a temporary database
```

Before every commit also run the secret scan (must print nothing):

```bash
git grep -nE 'AIza[0-9A-Za-z_-]{20,}'
```

The web app has no build step and no JS tests; check `web/app.js` for syntax after editing (any JS parser; on macOS
`osascript -l JavaScript` with `new Function(src)` works) and look at the page in a browser.

## Ship it (live site)

The live site runs on **PythonAnywhere (free)**; guide: `deploy/PYTHONANYWHERE.md`. To update it:

```bash
git archive --format=zip -o deploy/kite-pythonanywhere.zip HEAD
```

Upload the zip to PythonAnywhere, unzip over the old copy, then **Reload** on the Web tab. The live database lives at
`~/kite-data/kite.db` (outside the code folder, so updates never wipe it); a daily scheduled task (`scripts/daily.py`)
sends reminders, runs Autopilot and makes a backup. Health check: `https://<user>.pythonanywhere.com/api/health`.

An alternative self-hosted kit (Docker + Caddy on Oracle Cloud Always Free) is in `deploy/FREE_HOSTING.md`.

## Settings (environment variables, in `.env`, never committed)

| Variable | Meaning |
|---|---|
| `KITE_ENV=production` | Turns on production checks and security headers |
| `KITE_DB` | Path to the SQLite database |
| `KITE_PUBLIC_URL` | The site's https address (used in links and emails) |
| `KITE_ADMIN_TOKEN` | Token for the admin desk at `/admin` (24+ characters) |
| `KITE_VAULT_KEY` | Fernet key that encrypts uploaded documents (**back it up; without it documents can't be read**) |
| `KITE_VAULT_DIR` | Where encrypted uploads live (default: next to the database) |
| `KITE_EXPERTS` | `on` opens the human counsellor desk; default shows "coming soon" |
| `KITE_EXPERT_SLA` | Reply-time promise shown to students |
| `KITE_PARENT_FEATURES` | `on` = parent consent links for under-18s (default off) |
| `KITE_PAYMENTS` | Payments are off; everything is free |
| `KITE_SMTP_*`, `KITE_MAIL_FROM` | Email for password resets (optional) |
| `GEMINI_API_KEY` | Optional chat phrasing. **Rotate the key that was used during development** |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Optional WhatsApp reminders |

`python scripts/make_env.py <pythonanywhere-username>` writes a production `.env` with a fresh vault key and admin token.

## Where things stand (Dec 2026)

- ~1,800 colleges with official cut-offs (JoSAA, MHT-CET CAP engineering + pharmacy, MCC NEET, KCET, WBJEE), 32k+ cut-off
  rows, 7,571-institution NIRF directory, 68 exams, syllabus outlines for 66, 48 courses with 5-year career paths.
- See `NEXT_STEPS.md` for what to do next.
