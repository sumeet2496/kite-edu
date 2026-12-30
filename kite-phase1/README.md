# Kite Phase 1 — standalone app

This folder has only the Kite Phase 1 student experience:

- Landing page with career carousel, Science pathways, interest kite and 24 route stories
- Discover / Explore with filters, search and saved items
- Careers, courses, exams and colleges directories (real catalog data)
- 5-step quiz with results
- My Roadmap with visual pathways and degree tabs
- Profile / progress page and optional Supabase sync

Everything runs from local JSON data in `data/`. No database and no other Kite modules are needed.

## Run it

Needs Python 3.10 or newer.

macOS / Linux:

```bash
cd kite-phase1
./run.sh
```

Windows: double-click `run.bat`.

Or manually:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/phase1**. (`/` redirects there.)

Deep links like `/phase1/explore`, `/phase1/quiz`, `/phase1/roadmap`, `/phase1/courses`, `/phase1/exams` and `/phase1/colleges` work on refresh.

## Optional: save data in Supabase

Without Supabase, all data stays in the browser's localStorage.

1. In your Supabase project, open **SQL Editor** and run `supabase/schema.sql`.
2. Open **Authentication -> Sign In / Providers** and turn on **Allow anonymous sign-ins**.
3. Copy `.env.example` to `.env` and fill in:
   - `SUPABASE_URL` — Project Settings -> API -> Project URL
   - `SUPABASE_ANON_KEY` (or `SUPABASE_PUBLISHABLE_KEY`) — Project Settings -> API -> anon / publishable key
4. Restart the server. `GET /api/client-config` shows whether the browser config is active.

Never put the Supabase secret key in this app's `.env` for browser use.

## Files

- `app.py` — small FastAPI server: `/phase1` pages, `/api/phase1/*`, `/data/careers.json`, `/api/client-config`
- `web/phase1/` — the Phase 1 frontend (HTML, CSS, JS, images)
- `data/` — careers, catalog (exams + scholarships), course groups, colleges and college details
- `supabase/schema.sql` — tables and RLS policies for cloud sync
