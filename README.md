# 🪁 Kite — your companion from Class 11 to your college seat

Kite is one admissions companion for Indian students and their parents. A student picks their stream, and Kite stays with them through the whole journey:

**Discover → Choose → Prepare → Documents → Apply → Exams → Counselling → Join college**

- **Explore**: about 50 paths after 12th across every stream (engineering, medicine, law, design, commerce, CA/CS, defence, hotel management, liberal arts and more). A 1-minute interest quiz ranks them.
- **Plan**: eligibility from official rules, colleges with chance bands, and a route map with every date linked to its official source.
- **Prep**: week-by-week study plans fitted to the days left, mock-test tracking, weak-area advice and free official resources.
- **Apply**: step-by-step form guides, a Chrome autofill extension that never submits, photo and signature resizing, and an encrypted document vault with checks.
- **Counselling**: JoSAA, MCC, CSAS, MHT-CET CAP and CLAT choice lists, plus freeze/float/slide simulation, with a human counsellor for big decisions.
- **Ask Kite**: chat on the web and WhatsApp in English, Hindi and Marathi.

## Multi-agent design

Every message goes through an orchestrator (`kite/agent/engine.py`) to a specialist agent:

| Agent | Handles |
|---|---|
| Explorer | options after 12th, shortlists |
| Planner | eligibility, route map, colleges, calendar, reminders |
| Prep | syllabus, study plan, mock tests |
| Forms | form walkthroughs, autofill, documents |
| Counselling | choice lists, round simulation |
| Coach | essay feedback and mock interviews (never writes essays) |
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

**How matches work:** `kite/calibre.py` estimates the student's level from (best first) their real result, logged full mocks, or a 12-question diagnostic. Rank-based matches stay hidden until there is evidence; estimates are ranges, and the diagnostic can never make JEE Advanced/IIT seats a target. Not loaded yet: PwD and minority pools, MHT-CET all-India (JEE) seats, state medical quotas (85%), COMEDK general merit (only the regional KKR list is published), other states' counselling. Delhi University and most CUET colleges publish no official college-wise cut-off scores.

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
RAZORPAY_KEY_ID=... RAZORPAY_KEY_SECRET=...  # otherwise test mode
```

## From Class 10

Students in Class 9 or 10 get their own flow: onboarding asks about favourite subjects, how maths feels and their background
(city, school type, medium, family income band for scholarships, coaching, first-generation learner). `kite/after10.py` ranks
every option after 10th (PCM, PCB, PCMB, Commerce with and without Maths, Humanities, polytechnic diploma, ITI, open schooling)
with plain reasons and cautions, and the home page shows a Class 10 game plan (know yourself → stream → boards → Class 11
admission → head start). Each stream links to the paths it opens after 12th.

## Autopilot, scores and saved lists

- **Autopilot** (`kite/agent/autopilot.py`) manages the journey in an observe → plan → act → report loop. It takes only safe,
  reversible steps inside Kite (tracking eligible exams, making a study plan, building a dream/target/safe college list once it
  knows the student's level) and lists the rest as the student's next moves. It never fills or submits forms, pays, or picks
  counselling choices. It runs at sign-up, from the Home page or chat ("plan my week"), and daily for students who leave it on
  (scheduler thread, or `scripts/daily.py` on PythonAnywhere).
- **Prep level and journey readiness** (`kite/readiness.py`): two 0–100 scores with a breakdown and the single biggest gain,
  saved daily in `score_history` for a trend line.
- **Saved data per account:** college list (`saved_colleges`), course shortlist, tracked exams, plans, mocks and an activity feed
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
  -> discover and save colleges -> study plan -> check your chances (mock scores, only once an exam is within four months) ->
  documents -> forms -> exam day -> results and counselling (Class 10: interests -> stream -> boards -> Class 11 admission -> head
  start). The current step opens on the dashboard with everything needed to finish it; later steps stay locked, menu items for
  preparing and applying appear only when reached, and Autopilot acts only on steps the student has reached.
- **Plan B** (`kite/backup.py`): when an exam is within four months and the latest mocks put most of the student's own saved
  colleges out of reach, Autopilot adds colleges the same exams can still get them (marked "Plan B"), tracks the home-state exam
  as a backup, and recommends other courses that match the student's interests through different exams. Removed colleges and
  untracked exams are never re-added; switching course stays the student's choice.
- **Syllabus for every exam** (`kite/syllabi.py`): outlines for all 66 tracked exams with a test (incl. SAT, state CETs,
  olympiads, polytechnic entrances, SSB for defence entries); every one can drive a study plan.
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

Students sign up with an email or mobile number and a password (at the end of onboarding, or later from the Me tab for older accounts). Passwords are stored as salted scrypt hashes; login sessions last 60 days (`KITE_SESSION_DAYS`) and only their SHA-256 hash is stored. Password reset sends a 30-minute, single-use link by email (SMTP) or WhatsApp. Failed logins are throttled. Everything is free: paid plans are switched off (`KITE_PAYMENTS=off`).

## Going live

**Free:** follow [deploy/FREE_HOSTING.md](deploy/FREE_HOSTING.md) (Oracle Cloud Always Free + DuckDNS + Brevo, one setup script).

1. **Host** the Docker image anywhere that gives you a persistent disk: Render, Railway, Fly.io or a small VPS (Hetzner, DigitalOcean, Lightsail Mumbai). Mount the disk at `/data`.
2. **Configure** the variables in `.env.example`. With `KITE_ENV=production` the server refuses to start until the admin token, vault key, `https://` public URL and database path are set.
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
