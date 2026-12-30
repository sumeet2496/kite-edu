"""Build a clean, standalone, zero-secret Phase 1 zip ready to upload to PythonAnywhere.

Usage:
    .venv/bin/python scripts/build_phase1_pythonanywhere.py
Output:
    deploy/kite-phase1-pythonanywhere.zip
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DB = ROOT / "data" / "kite.db"
WEB_P1 = ROOT / "web" / "phase1"
OUT_DIR = ROOT / "deploy" / "phase1-bundle"
OUT_ZIP = ROOT / "deploy" / "kite-phase1-pythonanywhere.zip"

EXCLUDED_EXAMS = ("jee-main", "jee-advanced", "neet-ug")


def build_reference_db(target_db: Path):
    """Export strictly public reference tables (zero student PII, zero secrets)."""
    if target_db.exists():
        target_db.unlink()
    src = sqlite3.connect(str(SRC_DB))
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(str(target_db))

    dst.executescript("""
        CREATE TABLE exams (
            id TEXT PRIMARY KEY,
            name TEXT,
            body TEXT,
            category TEXT,
            description TEXT,
            fee TEXT,
            official_url TEXT,
            eligibility_summary TEXT,
            documents TEXT,
            status TEXT,
            is_sample INTEGER
        );
        CREATE TABLE exam_events (
            id INTEGER PRIMARY KEY,
            exam_id TEXT,
            kind TEXT,
            title TEXT,
            date TEXT,
            end_date TEXT,
            confirmed INTEGER,
            source_url TEXT
        );
        CREATE TABLE colleges (
            id TEXT PRIMARY KEY,
            name TEXT,
            city TEXT,
            state TEXT,
            type TEXT,
            nirf_rank INTEGER,
            hostel INTEGER,
            website TEXT,
            is_sample INTEGER
        );
        CREATE TABLE courses (
            id INTEGER PRIMARY KEY,
            college_id TEXT,
            name TEXT,
            goal TEXT,
            route TEXT,
            exam_id TEXT,
            seats INTEGER,
            fee_lakh_per_year REAL,
            metric TEXT,
            fee_note TEXT,
            fee_source TEXT
        );
        CREATE TABLE scholarships (
            id TEXT PRIMARY KEY,
            name TEXT,
            provider TEXT,
            amount TEXT,
            eligibility_text TEXT,
            deadline TEXT,
            confirmed INTEGER,
            official_url TEXT
        );
        CREATE TABLE cutoffs (
            id INTEGER PRIMARY KEY,
            course_id INTEGER,
            year INTEGER,
            round INTEGER,
            category TEXT,
            quota TEXT,
            closing_rank REAL,
            source_url TEXT,
            is_sample INTEGER
        );
        CREATE INDEX idx_courses_college ON courses(college_id);
        CREATE INDEX idx_courses_exam ON courses(exam_id);
        CREATE INDEX idx_courses_goal ON courses(goal);
        CREATE INDEX idx_events_exam ON exam_events(exam_id);
        CREATE INDEX idx_cutoffs_course ON cutoffs(course_id);
    """)

    excl_q = ",".join("?" for _ in EXCLUDED_EXAMS)
    rows = src.execute(
        f"""SELECT id,name,body,category,description,fee,official_url,eligibility_summary,documents,status,is_sample
            FROM exams WHERE status='approved' AND id NOT IN ({excl_q})""",
        EXCLUDED_EXAMS,
    ).fetchall()
    dst.executemany("INSERT INTO exams VALUES (?,?,?,?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    rows = src.execute(
        f"""SELECT id,exam_id,kind,title,date,end_date,confirmed,source_url
            FROM exam_events WHERE exam_id NOT IN ({excl_q})""",
        EXCLUDED_EXAMS,
    ).fetchall()
    dst.executemany("INSERT INTO exam_events VALUES (?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    rows = src.execute(
        "SELECT id,name,city,state,type,nirf_rank,hostel,website,is_sample FROM colleges"
    ).fetchall()
    dst.executemany("INSERT INTO colleges VALUES (?,?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    rows = src.execute(
        "SELECT id,college_id,name,goal,route,exam_id,seats,fee_lakh_per_year,metric,fee_note,fee_source FROM courses"
    ).fetchall()
    dst.executemany("INSERT INTO courses VALUES (?,?,?,?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    rows = src.execute(
        "SELECT id,name,provider,amount,eligibility_text,deadline,confirmed,official_url FROM scholarships"
    ).fetchall()
    dst.executemany("INSERT INTO scholarships VALUES (?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    # Keep only the latest GEN closing cutoff per course to keep the upload tiny and fast
    rows = src.execute(
        """SELECT id,course_id,year,round,category,quota,closing_rank,source_url,is_sample
           FROM cutoffs
           WHERE category='GEN'
           GROUP BY course_id
           HAVING MAX(year * 100 + COALESCE(round, 0))"""
    ).fetchall()
    dst.executemany("INSERT INTO cutoffs VALUES (?,?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])

    dst.commit()
    dst.execute("VACUUM")
    dst.close()
    src.close()


STANDALONE_APP_PY = '''"""KITE Phase 1 — Standalone FastAPI app for PythonAnywhere (zero secrets, read-only reference DB)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
WEB_P1 = WEB / "phase1"
REF_DB = ROOT / "data" / "reference.db"

EXCLUDED_EXAMS = ("jee-main", "jee-advanced", "neet-ug")
EXCL_SQL = ",".join("?" for _ in EXCLUDED_EXAMS)

GOAL_LABELS = {
    "science": "Pure Science & Research",
    "design": "Design & Architecture",
    "law": "Law & Policy",
    "management": "Management & Business",
    "commerce": "Commerce & Finance",
    "liberal-arts": "Liberal Arts & Humanities",
    "pharmacy": "Pharmacy & Life Sciences",
    "medicine": "Healthcare & Allied Sciences",
    "engineering": "Engineering & Technology",
}


def _con():
    con = sqlite3.connect(str(REF_DB))
    con.row_factory = sqlite3.Row
    return con


def _q(sql: str, params=()):
    con = _con()
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


def _q1(sql: str, params=()):
    rows = _q(sql, params)
    return rows[0] if rows else None


def _safe_json_list(val):
    if not val:
        return []
    if isinstance(val, list):
        return val
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


app = FastAPI(title="KITE Phase 1", version="1.0", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api/health")
def health():
    _q1("SELECT 1 AS ok")
    return {"ok": True, "mode": "phase1-standalone"}


@app.get("/api/phase1/catalog")
def get_catalog():
    exams = _q(
        f"""SELECT id, name, body, category, description, fee, official_url,
                   eligibility_summary, documents, is_sample
            FROM exams
            WHERE status='approved' AND id NOT IN ({EXCL_SQL})
            ORDER BY name""",
        EXCLUDED_EXAMS,
    )
    events_rows = _q(
        f"""SELECT id, exam_id, kind, title, date, end_date, confirmed, source_url
            FROM exam_events
            WHERE exam_id NOT IN ({EXCL_SQL})
            ORDER BY date IS NULL, date""",
        EXCLUDED_EXAMS,
    )
    events_by_exam = {}
    for ev in events_rows:
        events_by_exam.setdefault(ev["exam_id"], []).append({
            "id": ev["id"],
            "kind": ev["kind"],
            "title": ev["title"],
            "date": ev["date"],
            "end_date": ev["end_date"],
            "confirmed": bool(ev["confirmed"]),
            "source_url": ev["source_url"],
        })

    exam_counts = {
        r["exam_id"]: {"colleges": r["colleges"], "courses": r["courses"]}
        for r in _q(
            f"""SELECT exam_id, COUNT(DISTINCT college_id) AS colleges, COUNT(*) AS courses
                FROM courses
                WHERE exam_id IS NOT NULL AND exam_id NOT IN ({EXCL_SQL})
                GROUP BY exam_id""",
            EXCLUDED_EXAMS,
        )
    }

    enriched_exams = []
    for ex in exams:
        cnt = exam_counts.get(ex["id"], {"colleges": 0, "courses": 0})
        enriched_exams.append({
            "id": ex["id"],
            "name": ex["name"],
            "body": ex["body"],
            "category": ex["category"],
            "description": ex["description"],
            "fee": ex["fee"],
            "official_url": ex["official_url"],
            "eligibility_summary": ex["eligibility_summary"],
            "documents": _safe_json_list(ex["documents"]),
            "is_sample": bool(ex["is_sample"]),
            "events": events_by_exam.get(ex["id"], []),
            "college_count": cnt["colleges"],
            "course_count": cnt["courses"],
        })

    scholarships = _q(
        """SELECT id, name, provider, amount, eligibility_text, deadline, confirmed, official_url
           FROM scholarships ORDER BY name"""
    )
    for sc in scholarships:
        sc["confirmed"] = bool(sc["confirmed"])

    states = [r["state"] for r in _q("SELECT DISTINCT state FROM colleges WHERE state IS NOT NULL AND TRIM(state) != '' ORDER BY state")]
    college_types = [r["type"] for r in _q("SELECT DISTINCT type FROM colleges WHERE type IS NOT NULL AND TRIM(type) != '' ORDER BY type")]
    goals = [
        {"id": r["goal"], "label": GOAL_LABELS.get(r["goal"], r["goal"].replace("-", " ").title()), "courses": r["n"]}
        for r in _q("SELECT goal, COUNT(*) AS n FROM courses WHERE goal IS NOT NULL AND TRIM(goal) != '' GROUP BY goal ORDER BY n DESC")
    ]

    totals = {
        "exams": len(enriched_exams),
        "colleges": (_q1("SELECT COUNT(*) AS n FROM colleges") or {}).get("n", 0),
        "courses": (_q1("SELECT COUNT(*) AS n FROM courses") or {}).get("n", 0),
        "scholarships": len(scholarships),
    }

    return {
        "totals": totals,
        "exams": enriched_exams,
        "scholarships": scholarships,
        "facets": {
            "states": states,
            "college_types": college_types,
            "goals": goals,
            "exam_categories": sorted({e["category"] for e in enriched_exams if e["category"]}),
        },
    }


@app.get("/api/phase1/courses")
def list_courses(q: str = None, goal: str = None, exam: str = None, max_fee: float = None, limit: int = 120):
    where = [f"(c.exam_id IS NULL OR c.exam_id NOT IN ({EXCL_SQL}))"]
    params = list(EXCLUDED_EXAMS)
    if goal:
        where.append("c.goal = ?")
        params.append(goal)
    if exam:
        where.append("c.exam_id = ?")
        params.append(exam)
    if q and q.strip():
        like = f"%{q.strip()}%"
        where.append("(c.name LIKE ? OR c.goal LIKE ? OR c.route LIKE ?)")
        params.extend([like, like, like])
    if max_fee is not None:
        where.append("c.fee_lakh_per_year IS NOT NULL AND c.fee_lakh_per_year <= ?")
        params.append(max_fee)

    sql = f"""
        SELECT c.name, c.goal, c.exam_id, c.route, c.metric,
               e.name AS exam_name, e.official_url AS exam_url, e.eligibility_summary,
               COUNT(DISTINCT c.college_id) AS college_count,
               MIN(c.fee_lakh_per_year) AS min_fee,
               MAX(c.fee_lakh_per_year) AS max_fee,
               GROUP_CONCAT(DISTINCT c.college_id) AS sample_college_ids
        FROM courses c
        LEFT JOIN exams e ON e.id = c.exam_id
        WHERE {' AND '.join(where)}
        GROUP BY c.name, c.goal, c.exam_id, c.route
        ORDER BY college_count DESC, c.name ASC
        LIMIT ?
    """
    params.append(max(1, min(limit, 200)))
    rows = _q(sql, tuple(params))
    items = [
        {
            "name": r["name"],
            "goal": r["goal"],
            "goal_label": GOAL_LABELS.get(r["goal"], (r["goal"] or "").replace("-", " ").title()),
            "exam_id": r["exam_id"],
            "exam_name": r["exam_name"],
            "exam_url": r["exam_url"],
            "route": r["route"],
            "metric": r["metric"],
            "eligibility_summary": r["eligibility_summary"],
            "college_count": r["college_count"],
            "min_fee": r["min_fee"],
            "max_fee": r["max_fee"],
            "sample_college_ids": (r["sample_college_ids"] or "").split(",")[:5],
        }
        for r in rows
    ]
    return {"total": len(items), "items": items}


@app.get("/api/phase1/colleges")
def list_colleges(
    q: str = None,
    state: str = None,
    college_type: str = None,
    goal: str = None,
    exam: str = None,
    max_fee: float = None,
    sort: str = "nirf",
    page: int = 1,
    limit: int = 24,
):
    page = max(1, page)
    limit = max(1, min(limit, 60))
    where = ["1=1"]
    params = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        where.append("(col.name LIKE ? OR col.city LIKE ? OR col.state LIKE ? OR EXISTS (SELECT 1 FROM courses cx WHERE cx.college_id = col.id AND cx.name LIKE ?))")
        params.extend([like, like, like, like])
    if state:
        where.append("col.state = ?")
        params.append(state)
    if college_type:
        where.append("col.type = ?")
        params.append(college_type)
    if goal:
        where.append("EXISTS (SELECT 1 FROM courses cx WHERE cx.college_id = col.id AND cx.goal = ?)")
        params.append(goal)
    if exam:
        where.append("EXISTS (SELECT 1 FROM courses cx WHERE cx.college_id = col.id AND cx.exam_id = ?)")
        params.append(exam)
    if max_fee is not None:
        where.append("EXISTS (SELECT 1 FROM courses cx WHERE cx.college_id = col.id AND cx.fee_lakh_per_year IS NOT NULL AND cx.fee_lakh_per_year <= ?)")
        params.append(max_fee)

    wsql = " AND ".join(where)
    total = (_q1(f"SELECT COUNT(*) AS n FROM colleges col WHERE {wsql}", tuple(params)) or {}).get("n", 0)
    order_map = {
        "nirf": "col.nirf_rank IS NULL, col.nirf_rank ASC, col.name ASC",
        "name": "col.name ASC",
        "fee": "min_fee IS NULL, min_fee ASC, col.name ASC",
        "courses": "course_count DESC, col.name ASC",
    }
    order_by = order_map.get(sort, order_map["nirf"])
    offset = (page - 1) * limit
    rows = _q(
        f"""SELECT col.id, col.name, col.city, col.state, col.type, col.nirf_rank,
                   col.hostel, col.website, col.is_sample,
                   (SELECT COUNT(*) FROM courses cx WHERE cx.college_id = col.id) AS course_count,
                   (SELECT MIN(cx.fee_lakh_per_year) FROM courses cx WHERE cx.college_id = col.id AND cx.fee_lakh_per_year IS NOT NULL) AS min_fee,
                   (SELECT MAX(cx.fee_lakh_per_year) FROM courses cx WHERE cx.college_id = col.id AND cx.fee_lakh_per_year IS NOT NULL) AS max_fee,
                   (SELECT GROUP_CONCAT(DISTINCT cx.goal) FROM courses cx WHERE cx.college_id = col.id) AS goals,
                   (SELECT GROUP_CONCAT(DISTINCT cx.exam_id) FROM courses cx WHERE cx.college_id = col.id AND cx.exam_id IS NOT NULL) AS exams
            FROM colleges col
            WHERE {wsql}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?""",
        tuple(params) + (limit, offset),
    )

    items = []
    for r in rows:
        goals = [g for g in (r["goals"] or "").split(",") if g]
        exams = [e for e in (r["exams"] or "").split(",") if e]
        items.append({
            "id": r["id"],
            "name": r["name"],
            "city": r["city"],
            "state": r["state"],
            "type": r["type"],
            "nirf_rank": r["nirf_rank"],
            "hostel": bool(r["hostel"]),
            "website": r["website"],
            "is_sample": bool(r["is_sample"]),
            "course_count": r["course_count"],
            "min_fee": r["min_fee"],
            "max_fee": r["max_fee"],
            "goals": goals,
            "goal_labels": [GOAL_LABELS.get(g, g.replace("-", " ").title()) for g in goals],
            "exams": exams,
        })
    return {"total": total, "page": page, "limit": limit, "items": items}


@app.get("/api/phase1/colleges/{college_id}")
def get_college(college_id: str):
    col = _q1("SELECT id, name, city, state, type, nirf_rank, hostel, website, is_sample FROM colleges WHERE id = ?", (college_id,))
    if not col:
        raise HTTPException(404, "College not found")
    courses = _q(
        """SELECT c.id, c.name, c.goal, c.route, c.exam_id, c.seats, c.fee_lakh_per_year,
                  c.metric, c.fee_note, c.fee_source,
                  e.name AS exam_name, e.official_url AS exam_url, e.eligibility_summary, e.body AS exam_body
           FROM courses c
           LEFT JOIN exams e ON e.id = c.exam_id
           WHERE c.college_id = ?
           ORDER BY c.name ASC""",
        (college_id,),
    )
    for c in courses:
        c["goal_label"] = GOAL_LABELS.get(c["goal"], (c["goal"] or "").replace("-", " ").title())
        cu = _q1(
            "SELECT year, round, category, quota, closing_rank, source_url, is_sample FROM cutoffs WHERE course_id = ? ORDER BY year DESC, round DESC LIMIT 1",
            (c["id"],),
        )
        c["latest_cutoff"] = cu
    scholarships = _q("SELECT id, name, provider, amount, eligibility_text, deadline, confirmed, official_url FROM scholarships ORDER BY name LIMIT 6")
    for sc in scholarships:
        sc["confirmed"] = bool(sc["confirmed"])
    return {
        "college": {**col, "hostel": bool(col["hostel"]), "is_sample": bool(col["is_sample"])},
        "courses": courses,
        "scholarships": scholarships,
    }


# ---------------- Static + SPA routes (Phase 1 only) ----------------

@app.get("/", include_in_schema=False)
@app.get("/design-system", include_in_schema=False)
@app.get("/phase1", include_in_schema=False)
@app.get("/phase1/{subpath:path}", include_in_schema=False)
def phase1_page(subpath: str = ""):
    if subpath:
        candidate = (WEB_P1 / subpath).resolve()
        if str(candidate).startswith(str(WEB_P1.resolve())) and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(WEB_P1 / "index.html")


app.mount("/", StaticFiles(directory=str(WEB)), name="web")
'''

WSGI_PY = '''"""WSGI entry point for PythonAnywhere free tier.

Paste into your PythonAnywhere *_wsgi.py file (replace YOURNAME):

    import sys
    sys.path.insert(0, "/home/YOURNAME/kite-phase1")
    from wsgi import application
"""
from a2wsgi import ASGIMiddleware
from app import app

application = ASGIMiddleware(app)
'''

REQUIREMENTS_TXT = """fastapi
a2wsgi
"""

DEPLOY_MD = """# Deploy KITE Phase 1 to PythonAnywhere (Free — 5 Minutes)

This zip contains **Phase 1 only** — zero secrets, zero `.env` needed, zero Supabase setup, and an instant read-only SQLite reference database (`data/reference.db`) with 65 approved entrance exams, 23 scholarships, and 1,960 colleges.

## 1. Upload & unzip
1. Log in to **pythonanywhere.com** → **Files** tab → **Upload a file** → select `kite-phase1-pythonanywhere.zip`.
2. Open **Consoles** tab → **Bash** and run:
```bash
unzip -oq kite-phase1-pythonanywhere.zip -d kite-phase1
python3.12 -m venv ~/.venvs/kite-p1
~/.venvs/kite-p1/bin/pip install -q -r kite-phase1/requirements.txt
```
*(If `python3.12` isn't available, use the newest Python 3 version shown in your **Web** tab.)*

## 2. Configure the Web app
1. Open the **Web** tab → **Add a new web app** → **Manual configuration** → **Python 3.12**.
   *(If you already have a web app, just update the Virtualenv and WSGI file below.)*
2. Under **Virtualenv**, enter:
   `/home/YOURNAME/.venvs/kite-p1`
3. Click the **WSGI configuration file** link (`*_wsgi.py`), **delete everything in it**, paste:
```python
import sys
sys.path.insert(0, "/home/YOURNAME/kite-phase1")
from wsgi import application
```
   Replace `YOURNAME` with your PythonAnywhere username, then click **Save**.
4. Turn on **Force HTTPS** and click the green **Reload** button.

## 3. Open your live site
- Homepage: `https://YOURNAME.pythonanywhere.com/`
- Design System: `https://YOURNAME.pythonanywhere.com/design-system`
- Explore Careers: `https://YOURNAME.pythonanywhere.com/phase1/explore`
- Entrance Exams: `https://YOURNAME.pythonanywhere.com/phase1/exams`
- Colleges Directory: `https://YOURNAME.pythonanywhere.com/phase1/colleges`
- Health check: `https://YOURNAME.pythonanywhere.com/api/health`

## Updating later
Upload the new zip and run:
```bash
unzip -oq kite-phase1-pythonanywhere.zip -d kite-phase1
```
Then click **Reload** on the **Web** tab.
"""


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="10" fill="#F7F5F0"/>
  <path d="M32 10 L50 32 L32 54 L14 32 Z" fill="#191919"/>
  <path d="M32 18 L42 32 L32 46 L22 32 Z" fill="#F7F5F0"/>
  <path d="M32 54 L25 60" stroke="#E65332" stroke-width="3" stroke-linecap="round"/>
</svg>
"""


def main():
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    (OUT_DIR / "data").mkdir(parents=True)
    (OUT_DIR / "web" / "data").mkdir(parents=True)

    # Copy Phase 1 frontend
    shutil.copytree(WEB_P1, OUT_DIR / "web" / "phase1")
    shutil.copy2(ROOT / "web" / "data" / "careers.json", OUT_DIR / "web" / "data" / "careers.json")
    shutil.copy2(ROOT / "web" / "data" / "stories.json", OUT_DIR / "web" / "data" / "stories.json")
    (OUT_DIR / "web" / "icon.svg").write_text(ICON_SVG)

    # Build slim reference DB
    build_reference_db(OUT_DIR / "data" / "reference.db")

    # Write standalone backend & deploy docs
    (OUT_DIR / "app.py").write_text(STANDALONE_APP_PY)
    (OUT_DIR / "wsgi.py").write_text(WSGI_PY)
    (OUT_DIR / "requirements.txt").write_text(REQUIREMENTS_TXT)
    (OUT_DIR / "DEPLOY_PYTHONANYWHERE.md").write_text(DEPLOY_MD)

    # Zip it
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(OUT_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(OUT_DIR))

    # Clean temp staging folder to keep repo tidy
    shutil.rmtree(OUT_DIR)
    size_kb = OUT_ZIP.stat().st_size / 1024
    print(f"Built {OUT_ZIP} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
