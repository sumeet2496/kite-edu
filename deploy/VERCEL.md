# Host Kite on Vercel (serverless)

Vercel runs Kite as a serverless Python function. This works for a demo, but it is not a good fit for the full app. Read the limits below before you choose it.

## Limits you must accept

- The filesystem is read-only except `/tmp`. `/tmp` is wiped on every cold start, so the SQLite database and any uploaded files are lost when the function sleeps. Set `KITE_DB=/tmp/kite.db` only for a demo.
- The in-process reminder scheduler does not run. `KITE_SCHEDULER=off` is set by default. Use Vercel Cron or an external cron to call a reminder endpoint instead.
- Cold starts run `db.init()` and `seed.seed()`. The first request can take several seconds.
- Uploaded documents are not persistent. Use external storage (Supabase Storage) for production.
- Student workspace data (profile, quiz answers, saved items, roadmap items) is stored in Supabase from the browser, so it survives cold starts. If the Supabase env vars are missing, the browser falls back to localStorage.

For a real deployment with persistent SQLite data, use `deploy/PYTHONANYWHERE.md` or `deploy/FREE_HOSTING.md` instead.

## 1. Set up Supabase

1. Create a Supabase project.
2. Open **SQL Editor** and run the complete `supabase/schema.sql` file. It creates the auth/profile tables, the Kite workspace tables (`kite_profiles`, `kite_quiz_results`, `kite_saved_items`, `kite_roadmap_items`), indexes, triggers and Row Level Security policies.
3. Open **Authentication -> Sign In / Providers** and enable **Allow anonymous sign-ins**. Browser sync uses an anonymous Supabase user per browser.
4. Copy the **Project URL**, the **anon/publishable key** and the **secret key** from **Project Settings -> API**.

## 2. Deploy

### Current setup (project `kite-edu`)

The Vercel project `kite-edu` deploys the repository root with zero configuration. Vercel detects FastAPI from `requirements.txt` and loads the top-level `app` object from `app.py`, which re-exports `api/index.py`. The root `vercel.json` only sets the function duration and the files to exclude from the bundle.

- Keep **Settings -> Build & Deployment -> Root Directory** empty (Auto).
- Push to `main` to deploy. Production alias: https://kite-edu-tawny.vercel.app
- `KITE_AUTH_BACKEND=supabase` and the Supabase keys are required for production, see the variable list below.

### Setup steps

1. Push this repository to GitHub.
2. Import the repository in Vercel with an empty Root Directory.
3. Vercel reads `requirements.txt`, `vercel.json` and `app.py`, and serves the FastAPI app from `api/index.py`.
4. Add these environment variables in the Vercel project settings:
   - `KITE_ADMIN_TOKEN` (a long random secret, 24+ chars)
   - `KITE_VAULT_KEY` (a Fernet key)
   - `KITE_PUBLIC_URL=https://your-project.vercel.app`
   - `KITE_DB=/tmp/kite.db`
   - `KITE_AUTH_BACKEND=supabase`
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY` (or `SUPABASE_PUBLISHABLE_KEY`; same public key)
   - `SUPABASE_SECRET_KEY` (server only)
   - Optional: `GEMINI_API_KEY`, `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`
5. Deploy. The first request may be slow while the database seeds.

The approved Kite experience is served at `/phase1` (and `/phase1/*` deep links). Refresh works on every route because all paths route to `api/index.py`.

## 3. Local development

Copy `.env.example` to `.env.local` and fill the Supabase URL + anon/publishable key. `.env.local` is gitignored and overrides `.env`.

## 4. Optional: keep data across deploys

Move the SQLite data to a managed Postgres database and update `kite/db.py` to read `KITE_DB` as a Postgres URL. This is a larger change and is not included here.

## 5. Turn on Web Analytics

Vercel Web Analytics gives you visitors, page views, top pages, referrers and countries for the Phase 1 site. No extra npm package is needed: the page is plain HTML, so `web/phase1/index.html` already has the HTML script tag from the Vercel quickstart.

1. Open the project in the Vercel dashboard.
2. In the sidebar, open **Analytics** and click **Enable**. With the CLI, run `vercel project web-analytics enable kite-edu`.
3. Redeploy so Vercel adds the `/_vercel/insights/*` routes.
4. Visit your deployed `/phase1` page. In the browser Network tab you should see a request to `/_vercel/insights/view`.
5. Open **Analytics** in the dashboard to see the numbers after the first visits.

Notes:
- Pages are tracked by path (`/phase1`, `/phase1/explore`, `/phase1/colleges`, and so on). The script counts a new page view when the app changes the path without a full reload.
- Analytics only works on Vercel, after you click **Enable** and redeploy. On local or non-Vercel servers the script request returns 404 and nothing is recorded.
- If you enable Analytics after the first deploy, redeploy and promote the new deployment to production.

## Files added

- `api/index.py` - Vercel entry point exporting the FastAPI `app`.
- `app.py` - root entrypoint that re-exports `api.index:app` for Vercel's FastAPI preset.
- `vercel.json` - build, includeFiles and route configuration.
- `requirements-vercel.txt` - Python dependencies for Vercel (no temporalio).
- `supabase/schema.sql` - complete Supabase tables, indexes and RLS policies.
- `web/phase1/cloud.js` - optional browser Supabase sync with localStorage fallback.
