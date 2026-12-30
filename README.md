# Kite — There's more to a career than engineering or medicine.

Kite helps Indian students already preparing for JEE or NEET explore other career paths without dismissing the effort they have invested. Discover options beyond engineering and medicine, understand relevant courses and admission routes, and keep more possibilities on the table—without pressure to change your plan.

**Discover careers → Compare courses → Find colleges → Check entry routes → Prepare applications → Join**

- **Explore**: career and course paths across technology, design, business, law, science, agriculture, public service, hospitality and more. An interest quiz helps students find options to investigate.
- **Compare colleges**: browse by course, state, fees, institution type and published cut-off information. Estimates are clearly distinguished from official requirements.
- **Understand admissions**: follow official links for exams, portfolios, merit criteria and college-specific application steps where those routes are documented.
- **Apply**: step-by-step form guides, a Chrome autofill extension that never submits, photo and signature resizing, and an encrypted document vault with checks.
- **Stay on track**: see the next useful action for the student's current stage, without assuming that every student is preparing for an exam.
- **Ask Kite**: chat on the web and WhatsApp in English, Hindi and Marathi.

## Zero-login career explorer (`/`)

The page at `/` is Kite's zero-login career discovery flow for PCM, PCB and PCMB students. There are no accounts, passwords, payments or uploads on this page.

**Flow (multi-page):** Home (`/`) → Quiz (`/quiz`: 6 questions — up to 2 interests first, then stream, current status, exam pain point, work style, top priority) → Paths (`/paths`: grouped Kite Match feed with top 3 matches, 3 strong alternatives, then other eligible paths — 28 pathways with a match score, typical starting salary, hiring companies, a three-word reality check and a save shortlist; opening any path shows the entry route and a typical 10-year timeline) → Stories (`/stories`: 12 switcher profiles) → My plan (`/plan`: email + optional WhatsApp/Telegram handle → Gemini plan → download) → Coming soon (`/coming-soon`: features on the build list, clearly marked as not live yet). Every page has its own URL and shares the top navigation; "Start Exploring →" on Home starts a clean quiz at `/quiz`.

- **Frontend:** `web/explore.html` (Home), `web/quiz.html`, `web/paths.html`, `web/stories.html`, `web/plan.html`, `web/coming-soon.html`, shared `web/explore.css`, `web/explore.js` (page-aware), and the deterministic scoring engine `web/scoring.js` (plain HTML/CSS/JS, no build step). FastAPI serves each page at `/quiz`, `/paths`, `/stories`, `/plan` and `/coming-soon` (see `EXPLORER_PAGES` in `kite/app.py`). `scoreCareers(answers, careers)` in `web/scoring.js` applies the stream eligibility filter, scores each career out of 12 (interests +4, work style +3, pain point +2, priority +2, dropper boost +1) and returns `{ topMatches, strongAlternatives, otherEligible }` with `matchPercent` clamped to 62–98. The Python `explore_leads.recommend()` mirrors the same rules so plans agree with the feed.
- **Content:** `web/data/careers.json` (28 pathways: role routes, `salary`, `companies`, `reality`, `study`, `goals`, plus quiz fields `vibe`, `work_style`, `priority_tags`) and `web/data/stories.json` (12 switcher profiles with `previous_track`, `role`, `org`, `salary`, `quote`). Change a file, then bump the `CACHE` name in `web/sw.js` (currently `kite-v88`).
- **Deep links:** `/?stream=pcb`, `/?stream=pcm&vibe=law`, `/?status=neet`, plus optional `pain=facts|abstract|competition|no-doc-eng`, `work=desk|creative|hands-on|lab` and `goal=earning|early|stability|creative` (combine freely; `vibe` accepts a comma list). Pre-selects quiz answers; when all six answers are present the results open directly. A deep link replaces saved answers for the fields it names and leaves the rest empty, so a Telegram link never mixes with an old quiz result. The URL is kept in sync as the quiz is completed, and answers survive a refresh.
- **Shortlist:** saved in `localStorage` as `kite.shortlist.v1`. After 1+ saved path, a sticky bar appears: "Get your shortlist + 2027 exam deadline alerts." The same list feeds the plan request and the CSV export.
- **Local setup:** run the normal app (`.venv/bin/uvicorn kite.app:app --port 8000`) and open `http://localhost:8000`.
- **Leads API:** `POST /api/leads` accepts `contact` (email, required), optional `handle` (WhatsApp/Telegram), `stream`, `status`, `pain_point`, `work_style`, `vibes`, `goal`, `shortlisted_career_ids` and `feature_interest` (`deadlines`, `roadmap`, `autofill`, `mentorship`). Throttled to 8 per IP per hour.
- **Plan API:** `POST /api/plan` takes the same fields and generates the plan server-side with Gemini (`kite/llm.py`: `GEMINI_API_KEY`, `GEMINI_MODEL`). If Gemini is unavailable or fails, Kite returns a deterministic data-driven plan (`plan_source: kite-template`). Gemini output that is returned uses `plan_source: gemini`. Throttled to 5 plans per IP per hour. The plan text is stored in the same lead row (`plan`, `plan_source`, `plan_requested`).
- **Where leads are stored:** every lead/plan is written to the `explore_leads` table in the SQLite database at `KITE_DB` (default `data/kite.db`). When `SUPABASE_URL` and `SUPABASE_SECRET_KEY` (or `SUPABASE_SERVICE_ROLE_KEY`) are set, the server also upserts the lead into Supabase table `public.explore_leads` (keyed on `email`, via REST with the secret key). Run `supabase/migrations/0002_explore_leads.sql` and then `0003_explore_quiz_fields.sql` in the Supabase SQL editor first. Without those variables the mirror is skipped silently and the local SQLite row still works. Never expose the secret key to the frontend.
- **Plan download:** the "Download my plan" button builds a standalone printable HTML file in the browser from the returned Markdown (`kite-plan-YYYY-MM-DD.html`); no server round-trip is needed.
- **CSV export:** `curl -H "x-admin-token: $KITE_ADMIN_TOKEN" http://localhost:8000/api/leads/export -o kite-leads.csv` (401 without the admin token). Columns: `id, contact, handle, stream, status, pain_point, work_style, goal, vibes, shortlisted_career_ids, feature_interest, plan_requested, plan_source, created_at`. The plan body stays in SQLite/Supabase, not in the CSV.
- **Stories:** `web/data/stories.json` holds the 12 provided profiles. Cards show initials, previous track, current role and organisation, salary and quote — there is no "Illustrative" label and no `photo`/`verified` fields. Keep `story_ids` on each pathway in sync with `career_ids` in the stories file (drawers fall back to same-vibe stories when a path has no direct link).
- **Salary disclaimer:** salary ranges are typical entry estimates shown on cards, in the drawer, in the plan and in both footers — never guarantees.
- **Tests:** `.venv/bin/python -m unittest tests.test_kite` covers lead validation, storage, plan generation (Gemini mock + template fallback), Supabase mirror payload/skip, CSV export and the career/story data files.

## Multi-agent design

Every message goes through an orchestrator (`kite/agent/engine.py`) to a specialist agent:

| Agent | Handles |
|---|---|
| Explorer | options after 12th, shortlists |
| Planner | eligibility, route map, colleges, calendar, reminders |
| Prep | syllabus, mock tests and official resources for supported entry routes |
| Forms | form walkthroughs, autofill, documents |
| Counselling | choice lists, round simulation |
| QA | answers from verified notices, always with the source |
| Expert | hands off to a human counsellor |

NLU, routing and the tools are Kite's own deterministic code (`kite/agent/nlu.py`, `kite/tools.py`). Gemini is optional and is used only to phrase replies. A grounding check rejects any model output that adds dates, numbers or links not present in the verified facts.

## Trust rules built into the code

- Facts (dates, eligibility, cut-offs) come only from the database. Changes go through **admin review** (`/admin.html`) against the official source before students see them. Unconfirmed dates are labelled *expected*.
- No seat guarantees, no seat brokering, no essay writing.
- Money decisions above ₹50,000 go to a human.
- The student enters OTPs, solves captchas, pays and accepts declarations. Kite never stores portal passwords or full Aadhaar (only the last 4 digits).
- Parent consent (DPDP) is required before personal data is used. No ads and no tracking of children.

## Data

`kite/seed.py` and `kite/data_more.py` hold 44 entrance exams with official links, 220+ institutions (IITs, NITs, IIITs, AIIMS, NLUs, IISERs, NIDs, NIFTs, IHMs, DU colleges, state and private universities) with their counselling routes, 470+ programmes, 23 scholarships and the career catalog (`kite/catalog.py`).

Official data loaded on every start (idempotent):

| File | What | Source |
|---|---|---|
| `kite/data/josaa_2026_orcr.json` | JoSAA 2026 final round (R5): every IIT, NIT, IIIT and GFTI programme, all categories, HS/OS/AI quotas, gender-neutral and female-only pools | josaa.admissions.nic.in (current ORCR) |
| `kite/data/mhtcet_cap.json` | MHT-CET CAP 2026 rounds III and IV, Maharashtra seats, every engineering college, state-level percentiles by category (plus ladies' seats) | fe2026.mahacet.org cut-off PDFs |
| `kite/data/mhtcet_pharmacy.json` | MHT-CET CAP 2026 rounds III and IV for B.Pharm and Pharm.D, ~390 Maharashtra pharmacy colleges (mostly private) | ph2026.mahacet.org cut-off PDFs |
| `kite/data/mcc_2026.json` | MCC NEET-UG 2026 round 3: closing ranks for all-India quota seats in MBBS, BDS and B.Sc Nursing, covering government colleges (15% AIQ), AIIMS, JIPMER and deemed/private universities | mcc.nic.in allotment result |
| `kite/data/nirf_2025.json` | NIRF 2025: ranked lists, rank bands and every participating institution (7,500+) for the Colleges directory | nirfindia.org |

`kite/official_cutoffs.py` loads the first two; it replaces secondary-portal copies of the same year and creates colleges that weren't in Kite yet. `kite/institutes.py` builds the directory and links it to Kite's colleges.

**Product scope:** JEE Main, JEE Advanced, NEET UG, and course paths that depend on them are excluded from student-facing discovery, exam tracking, score entry, and college matching. Some legacy source records remain in the database for historical/reference purposes; they are filtered from public career guidance. College requirements and dates must be verified against each institution's current official notice.

Other cut-offs can still be imported with `python -m kite.importer` and approved in the admin console.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/uvicorn kite.app:app --port 8000
```

Open http://localhost:8000. The admin console is at `/admin.html` (token: `KITE_ADMIN_TOKEN`).

Optional `.env` settings (never commit this file):

```
GEMINI_API_KEY=...            # optional language layer
GEMINI_MODEL=gemini-2.5-flash
KITE_ADMIN_TOKEN=change-me-admin
KITE_UNLOCK_ALL=1             # unlock paid features while testing
WHATSAPP_TOKEN=... WHATSAPP_PHONE_ID=...   # otherwise messages go to a simulated outbox
SUPABASE_URL=... SUPABASE_PUBLISHABLE_KEY=... SUPABASE_SECRET_KEY=...
CASHFREE_APP_ID=... CASHFREE_SECRET_KEY=... CASHFREE_ENVIRONMENT=sandbox
KITE_AUTH_BACKEND=supabase              # only after applying supabase/migrations
KITE_PAYMENTS=off                       # turn on only after Cashfree sandbox/webhooks are verified
```

## From Class 10

Students in Class 9 or 10 get their own flow: onboarding asks about favourite subjects, how maths feels and their background
(city, school type, medium, family income band for scholarships, coaching, first-generation learner). `kite/after10.py` ranks
every option after 10th (PCM, PCB, PCMB, Commerce with and without Maths, Humanities, polytechnic diploma, ITI, open schooling)
with plain reasons and cautions, and the home page shows a Class 10 game plan (know yourself → stream → boards → Class 11
admission → head start). Each stream links to the paths it opens after 12th.

## Autopilot, scores and saved lists

- **Autopilot** (`kite/agent/autopilot.py`) manages the journey in an observe → plan → act → report loop. It takes only safe,
  reversible steps inside Kite (tracking eligible exams, building a dream/target/safe college list once it
  knows the student's level) and lists the rest as the student's next moves. It never fills or submits forms, pays, or picks
  counselling choices. It runs at sign-up, from the Home page or chat ("plan my week"), and daily for students who leave it on
  (scheduler thread, or `scripts/daily.py` on PythonAnywhere).
- **Prep level and journey readiness** (`kite/readiness.py`): two 0–100 scores with a breakdown and the single biggest gain,
  saved daily in `score_history` for a trend line.
- **Saved data per account:** college list (`saved_colleges`), course shortlist, tracked exams, mock scores and an activity feed
  (`activity`) of what the student and Autopilot changed.
- **Student tools** (`kite/features.py`): a public marks-to-rank predictor (JEE Main/Advanced, NEET, MHT-CET, CLAT) checked
  against last year's official closing ranks; a study timer with daily goal and streak (logged hours feed the prep level);
  side-by-side college compare; preferred engineering branches, which Autopilot uses; a fees and education-loan calculator.
- **Documents tab** (`documents.vault`): every document the student needs, marked mandatory or optional with the reason
  (category, state, each tracked form's list), status (ready / needs a fix / expiring / missing), the earliest form deadline it is
  needed by, how to get it and how long that takes. Photos and signatures are resized to fit all tracked forms in one click.
  Files are encrypted (Fernet) in `<db dir>/vault` and mirrored by `scripts/backup.py`.
- **Form filler**: one card per tracked form (deadline, % ready, missing details, documents, copy-ready answers). Students fill
  "form details" once (parents' names, address, PIN, school, roll numbers). The **Kite Form Filler** extension
  (`/api/extension.zip`) fills any application page by matching field labels, attaches the student's own photo/signature resized
  for that portal, highlights everything for checking, and never touches passwords, OTPs, captchas, payment or Aadhaar-number
  fields, and never submits.
- **Saved data**: everything lives in the SQLite database per account; Me → "Your saved data" shows it, exports it as JSON, and a
  login on any device restores it.
- **Step-by-step dashboard** (`kite/flow.py`): one step at a time, top to bottom: interests -> shortlist courses -> pick exams
  -> discover and save colleges -> check your chances (mock scores, only once an exam is within four months) ->
  documents -> forms -> exam day -> results and counselling (Class 10: interests -> stream -> boards -> Class 11 admission -> head
  start). The current step opens on the dashboard with everything needed to finish it; later steps stay locked, menu items for
  preparing and applying appear only when reached, and Autopilot acts only on steps the student has reached.
- **Plan B** (`kite/backup.py`): when an exam is within four months and the latest mocks put most of the student's own saved
  colleges out of reach, Autopilot adds colleges the same exams can still get them (marked "Plan B"), tracks the home-state exam
  as a backup, and recommends other courses that match the student's interests through different exams. Removed colleges and
  untracked exams are never re-added; switching course stays the student's choice.
- **Syllabus for every exam** (`kite/syllabi.py`): outlines and official resources for all 66 tracked exams (incl. SAT, state CETs,
  olympiads, polytechnic entrances, SSB for defence entries). The legacy week-by-week planner has been retired; the new
  preparation-planning experience remains part of the product specification and is not implemented yet.
- **Human in the loop** (`kite/experts.py`) — **coming soon** by default (`KITE_EXPERTS=on` switches the desk on once counsellors
  are available):: Kite's agents do routine work, but at set checkpoints a counsellor is brought in:
  before a counselling choice list is locked, before responding to a seat offer, when a certificate has a name or date mismatch,
  when a ready form is about to be submitted, when saved colleges exceed the budget, when mock scores keep dropping, and for a
  Class 10 stream decision. Required checkpoints become Autopilot steps. "Talk to an expert" sits beside Ask Kite: topics, a
  contact choice (reply in Kite, phone call, WhatsApp), preferred time, and a reply thread. Requests carry the student's profile
  to the admin expert desk (`/admin`), where staff reply; replies reach the student in Kite and on WhatsApp.
  `KITE_EXPERT_SLA` sets the reply-time promise shown to students.
- **More exams** (`kite/exams_more.py`): state CETs (KEAM, GUJCET, OJEE, BCECE, TNEA), private universities, Navy/Army
  JEE-based entries, SAT, polytechnic entrances after Class 10 and olympiads; 68 in all.

## Accounts

Students sign up with an email or mobile number and a password. The default local backend stores salted scrypt password hashes and hashed 60-day sessions. Failed logins are throttled.

### Supabase authentication and student profiles

The app can use Supabase Auth and Postgres for new account credentials and student profiles. Apply `supabase/migrations/0001_auth_and_student_profiles.sql` in the Supabase Dashboard's **SQL Editor** (or with the Supabase CLI), then configure these values in the local `.env` or production environment:

```
KITE_AUTH_BACKEND=supabase
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY=YOUR_SERVER_ONLY_SECRET_KEY
```

The publishable key is used only for server-to-Supabase requests. The secret key is server-only and bypasses RLS; never put it in frontend code. Keep email confirmation enabled in Supabase Auth and configure its SMTP and redirect URLs before launch. The app stores Supabase access and refresh tokens in HttpOnly, SameSite cookies; production cookies require HTTPS. The migration creates per-user RLS for profiles, and prevents users from assigning roles to themselves. Provision administrators only through trusted SQL or a server-only process.

**Migration status:** Supabase-backed signup, login and profile persistence are implemented behind `KITE_AUTH_BACKEND=supabase`. Existing SQLite operational data (applications, conversations, saved lists and other student records) has not yet been migrated; legacy access is disabled unless `KITE_AUTH_ALLOW_LEGACY=1` is deliberately enabled during a transition. Do not switch a production instance until the Supabase project is configured, the migration is applied, test accounts pass isolation checks, and existing student records have a reviewed migration plan. Local development defaults to SQLite so existing offline tests remain repeatable.

## Going live

**Free:** follow [deploy/FREE_HOSTING.md](deploy/FREE_HOSTING.md) (Oracle Cloud Always Free + DuckDNS + Brevo, one setup script).

1. **Host** the Docker image anywhere that gives you a persistent disk: Render, Railway, Fly.io or a small VPS (Hetzner, DigitalOcean, Lightsail Mumbai). Mount the disk at `/data`.
2. **Configure** the variables in `.env.example`. With `KITE_ENV=production` the server refuses to start until the admin token, vault key, `https://` public URL, persistent database path, and Supabase URL/publishable/secret keys are set.
3. **Email:** set the `KITE_SMTP_*` values (Brevo, Amazon SES, Zoho…) so password-reset emails go out. Without them reset links only appear in the server log.
4. **Domain + HTTPS:** point your domain at the host; all the hosts above issue certificates automatically.
5. **Backups:** run `python scripts/backup.py` daily (the host's cron/scheduled job) and copy `/data/backups` off the server (rclone to S3/R2/Backblaze). Restoring is just un-gzipping a backup to `KITE_DB`.
6. **Monitoring:** point an uptime checker (UptimeRobot, Better Stack) at `/api/health`; errors and slow requests are logged with their path.

The database is SQLite in WAL mode, which comfortably serves thousands of students on one server. Run a single process (the Dockerfile does) because reminders run inside it.

## Autofill extension

Open `chrome://extensions`, turn on Developer mode, choose **Load unpacked** and pick the `extension/` folder. Paste your Kite code from **Apply → Autofill**. The extension highlights every field it fills, skips password/OTP/captcha/payment fields, and never submits.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Layout

```
kite/        FastAPI app, database, rules, agents, prep, journey, reminders, payments
web/         PWA: landing, onboarding, companion app, admin console, parent and consent pages
extension/   Chrome MV3 autofill extension
tests/       offline end-to-end tests
```
