# Architecture

Python 3.12+ (developed on 3.15), FastAPI, SQLite (WAL, FTS5), a plain-JS single-page app with no build step, and a Chrome
extension. One process serves the API and the web app.

```
web/ (SPA: index.html, app.js, styles.css, sw.js)     extension/ (Kite Form Filler, Chrome MV3)
        │  fetch /api/*  (header x-kite-token)                │ fetch /api/autofill/* with the student's link code
        ▼                                                     ▼
kite/app.py  ── FastAPI routes, auth (me / consented), page routes (/home, /forms, /exam/<id> …), admin
   │
   ├─ agent/         chat + agents
   │    engine.py      NLU → guardrails → specialist (planner, explorer, prep, forms, counselling, coach, qa, expert)
   │    nlu.py         intent rules (English / Hindi / Marathi)
   │    autopilot.py   the background agent: observe → plan → act → report (see below)
   │    coach.py       essay / interview feedback (never writes essays)
   ├─ flow.py        the step-by-step dashboard flow and each step's panel
   ├─ backup.py      Plan B (exam near + mocks short)
   ├─ profiling.py   "Kite asks" one question at a time instead of a long form
   ├─ readiness.py   prep level + journey readiness scores, activity feed
   ├─ rules.py       eligibility rules, college matching (chance bands from last year's cut-offs)
   ├─ calibre.py     marks → percentile/rank models, the 10-minute diagnostic
   ├─ prep.py + syllabi.py   syllabus outlines, official resources, mock tracking
   ├─ documents.py   encrypted vault, checks, resize, what's mandatory and by when
   ├─ autofill.py    form answers, field-label matching for the extension
   ├─ experts.py     human-in-the-loop checkpoints and counsellor desk (off until KITE_EXPERTS=on)
   ├─ careers.py     5-year career path per course
   ├─ catalog.py, after10.py   courses after 12th and options after 10th
   ├─ official_cutoffs.py, real_data.py, seed.py, data_more.py, exams_more.py   data loading
   ├─ accounts.py    login, sessions (s_ tokens, sha256 stored), resets, throttling
   ├─ supabase.py    optional Supabase Auth and student-profile adapter
   ├─ payments.py    Cashfree order creation, server-side verification, signed idempotent webhooks
   ├─ db.py          schema + idempotent MIGRATIONS list, query helpers
   └─ reminders.py, whatsapp.py, llm.py, cms.py, institutes.py, features.py, counselling.py, journey.py
```

## Data model (SQLite, `kite/db.py`)

- Reference data: `exams`, `exam_events` (dates; `confirmed` flag + `source_url`), `eligibility_rules`, `colleges`,
  `courses` (goal, route, exam_id, metric = rank / percentile / score / holistic), `cutoffs` (year, round, category, quota
  AI/HS/OS, gender_pool, closing_rank, source_url), `institutes` (NIRF directory), `scholarships`, `notices`,
  `portal_field_maps`, `form_guides`.
- Per student (every table has `student_id`): `student_exams`, `shortlist` (courses), `saved_colleges`,
  `mock_tests`, `diagnostics`, `study_sessions`, `documents` (encrypted file on disk), `applications`, `choice_lists`,
  `reminders`, `messages`, `activity`, `score_history`, `expert_tickets` (+ `expert_messages`), `agent_state`.
- Payment orders live in `payments`; verified Cashfree webhook event keys are stored in
  `cashfree_webhook_events` so duplicate notifications cannot activate a plan twice.
- `students.prefs` is a JSON bag for soft state: background answers, branches, flow confirmations
  (`shortlist_confirmed`, `colleges_confirmed`, `flow_skipped`), `removed_colleges`, Autopilot bookkeeping
  (`doc_reminders`, `plan_b_exams`, `autopilot`), form details (`form`).
- Schema changes go in `db.MIGRATIONS` (each statement is tried and ignored if already applied). Existing databases are
  upgraded on start; `seed.seed_more()` also adds new exams/rules to old databases.

## The agent (Autopilot)

`autopilot.run(student_id)`: build state → `plan_steps()` lists steps as `("auto"|"ask", title, why, tab, fn)` → only steps
the student has reached in the flow may act (`flow.compute()["reached"]`) → run `auto` steps, log each to `activity` →
return done / todo / brief. If it built a college list it runs once more so the new colleges' exams get tracked.

It runs at sign-up, on "Run now", from chat ("plan my week"), after important changes (`_autopilot_after_change`:
shortlist, mock, progress, answers, colleges-ok) and daily (scheduler thread or `scripts/daily.py`).

Safety rules baked in: only the student's own Kite data changes; everything is reversible; removed colleges/untracked exams
are remembered and never re-added; no form submission, payment, or counselling choice is ever made for the student.

## Frontend

`web/app.js` is one file, organised by `// ---------- section ----------` comments. Routing: `ROUTES` / `route()` /
`openTab(name, push, replace, sub)`; every page and section has an address (`/explore/colleges`, `/exam/jee-main`).
Pages are split into sections by `SUBS` (built at load by `buildSubs()`); the home page has Today and My lists sections. The dashboard is `restructureHome()` + `loadFlow()`
+ `renderFlow()` / `flowPanel()`. Pages not yet reached are locked by `pageLocked()` / `PAGE_GATE`; menus by `gateMenus()`.
Onboarding still collects a student's admissions stage and background, but the dashboard follows the same discovery-first, nine-step roadmap for every Class 11/12 student: interests, careers/courses, colleges, exams, preparation, documents, forms, exam day and results. The dashboard does not display the student's selected admissions stage; recommendations and routes remain personalized to their saved interests, goals and education level. Class 10 students keep age-appropriate stream and board steps. Cut-off and entrance-exam links point to official sources, and the expert link is shown only when the desk is enabled. Course cards show a typical 10-year pathway.
Mock scores are reviewed wherever the student is in the shared roadmap, using sourced prior-year cut-offs; students choose whether to add any suggested courses.
Bump `CACHE` in `web/sw.js` whenever web files change, or students keep the old version.

## Data sources

All cut-offs are official 2026 counselling results: JoSAA ORCR, MHT-CET CAP (CET Cell), MCC round 3, KCET round 3 (KEA),
WBJEE OR-CR (admissions.nic.in). Parsed with pdfplumber outside the app (scripts were in a scratch folder; the parsed JSON
is in `kite/data/`). Loaders: `official_cutoffs.load_all()`; `load_state()` is the generic loader for a state's file.
