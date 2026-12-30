# Next steps

In rough priority order. Each item says where to look.

## 1. Ship what's built
- Upload the latest `deploy/kite-pythonanywhere.zip` to PythonAnywhere and Reload (see `README.md` → Ship it).
- Make sure the daily scheduled task runs `scripts/daily.py` (reminders, Autopilot, backup).
- **Rotate the Gemini API key** used during development and put the new one only in the server's `.env`.
- Back up `KITE_VAULT_KEY` somewhere safe; uploaded documents can't be decrypted without it.

## 2. Data gaps (biggest product risk)
- **More official cut-offs** (`kite/official_cutoffs.py` → `load_state()` takes `{year, round, state, source, rows:[…]}`):
  - TS EAPCET and AP EAPCET last-rank statements (sites were down / need a real browser when tried).
  - COMEDK (only the KKR list was public), MCC rounds 1–2 and stray, state NEET quotas (Maharashtra lists are login-gated).
  - CLAT 2026 NLU-wise closing ranks; DU/CSAS has no published cut-offs (CUET-score based).
  - KCET: only the GM and ST columns are loaded; Karnataka's reservation groups (1G, 2A…, SC sub-groups) don't map to
    Kite's categories yet. PwD and minority pools are not loaded anywhere.
- **Exam dates**: the 24 exams in `kite/exams_more.py` have no dates yet; add them to `exam_events` from official notices
  (admin CMS → pending changes, or `real_data.py`).
- Career paths (`kite/careers.py`) are field templates; add course-specific milestones for the most popular courses.

## 3. Product
- **Human counsellors**: the desk, checkpoints and admin replies are built (`kite/experts.py`, `/admin`). Set
  `KITE_EXPERTS=on` once someone can answer; decide the SLA text.
- **Class 10 flow** is simpler than Class 11–12 (interests → stream → boards → Class 11 admission). Add state-wise Class 11
  admission dates (e.g. Maharashtra FYJC) and board exam timetables.
- Form filler extension: test on real portals in season and add `portal_field_maps` where label matching misses fields.
- Password-reset email needs an SMTP provider (`KITE_SMTP_*`); PythonAnywhere free blocks most outbound SMTP, so
  WhatsApp or a paid plan may be needed.
- Payments remain switched off (`KITE_PAYMENTS=off`) until Cashfree sandbox checkout, webhook signature verification,
  and duplicate-event handling have been verified with merchant credentials.

## 4. Engineering
- `kite/app.py` (~1.4k lines) and `web/app.js` (~1.6k lines) are large single files; split by area when convenient
  (FastAPI `APIRouter`s; JS modules) — keep behaviour identical and run the tests.
- No JS tests: add Playwright smoke tests for sign-up → dashboard → shortlist → college list.
- SQLite is fine at this scale; if traffic grows, move to Postgres (would also need hosting other than PythonAnywhere
  free, which blocks database connections). The SQL uses SQLite features (`INSERT OR IGNORE`, `json_extract`, FTS5).

## Known quirks
- The first start on an empty database takes ~1 minute (seeding + cut-off loading).
- `data/kite.db` on the dev Mac is a local test copy; live data is only on the server.
- After web changes, bump the service-worker cache name in `web/sw.js`.
