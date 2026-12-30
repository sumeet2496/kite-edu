"""Kite Phase 1 — standalone server.

Serves only the /phase1 student experience and the read-only data it needs:
careers, pathways, quiz, roadmap, courses, colleges and exams.
Local data lives in ./data as JSON, so no database is needed.

Run:
    uvicorn app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

ROOT = Path(__file__).resolve().parent
WEB_PHASE1 = (ROOT / "web" / "phase1").resolve()
DATA = ROOT / "data"


def _load_env() -> None:
    """Load .env.local then .env (real environment variables win)."""
    for name in (".env.local", ".env"):
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_env()

app = FastAPI(title="Kite Phase 1", docs_url=None, redoc_url=None, openapi_url=None)


@lru_cache(maxsize=None)
def _json(name: str):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def _public_college(col: dict) -> dict:
    return {k: v for k, v in col.items() if not k.startswith("_")}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/phase1", status_code=307)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True, "app": "kite-phase1"}


@app.get("/api/client-config", include_in_schema=False)
def client_config():
    """Public Supabase config only. The secret key is never sent to the browser."""
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_ANON_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    ok = bool(url and key)
    return {"supabaseUrl": url if ok else "", "supabaseAnonKey": key if ok else ""}


@app.get("/icon.svg", include_in_schema=False)
def icon():
    return FileResponse(ROOT / "web" / "icon.svg", media_type="image/svg+xml")


@app.get("/data/careers.json", include_in_schema=False)
def careers_json():
    return FileResponse(DATA / "careers.json", media_type="application/json")


@app.get("/api/phase1/catalog", include_in_schema=False)
def catalog():
    return _json("catalog.json")


@app.get("/api/phase1/courses", include_in_schema=False)
def list_courses(q: Optional[str] = None, goal: Optional[str] = None, exam: Optional[str] = None,
                 max_fee: Optional[float] = None, limit: int = 80):
    items = _json("courses.json")["items"]
    needle = (q or "").strip().lower()
    out = []
    for it in items:
        if goal and it.get("goal") != goal:
            continue
        if exam and it.get("exam_id") != exam:
            continue
        if max_fee is not None and (it.get("min_fee") is None or it["min_fee"] > max_fee):
            continue
        if needle:
            hay = " ".join(str(it.get(k) or "") for k in ("name", "goal", "route")).lower()
            if needle not in hay:
                continue
        out.append(it)
        if len(out) >= max(1, min(limit, 200)):
            break
    return {"total": len(out), "items": out}


@app.get("/api/phase1/colleges", include_in_schema=False)
def list_colleges(q: Optional[str] = None, state: Optional[str] = None, college_type: Optional[str] = None,
                  goal: Optional[str] = None, exam: Optional[str] = None, max_fee: Optional[float] = None,
                  sort: str = "nirf", page: int = 1, limit: int = 24):
    page = max(1, page)
    limit = max(1, min(limit, 60))
    needle = (q or "").strip().lower()
    res = []
    for col in _json("colleges.json"):
        if needle:
            hay = " ".join([str(col.get(k) or "") for k in ("name", "city", "state")] + col.get("_course_names", [])).lower()
            if needle not in hay:
                continue
        if state and col.get("state") != state:
            continue
        if college_type and col.get("type") != college_type:
            continue
        if goal and goal not in (col.get("goals") or []):
            continue
        if exam and exam not in (col.get("exams") or []):
            continue
        if max_fee is not None and (col.get("min_fee") is None or col["min_fee"] > max_fee):
            continue
        res.append(col)

    def key_nirf(c):
        return (c.get("nirf_rank") is None, c.get("nirf_rank") or 0, c.get("name") or "")

    def key_name(c):
        return (c.get("name") or "")

    def key_fee(c):
        return (c.get("min_fee") is None, c.get("min_fee") or 0, c.get("name") or "")

    def key_courses(c):
        return (-(c.get("course_count") or 0), c.get("name") or "")

    keyfn = {"name": key_name, "fee": key_fee, "courses": key_courses}.get(sort, key_nirf)
    res.sort(key=keyfn)
    total = len(res)
    start = (page - 1) * limit
    return {"total": total, "page": page, "limit": limit, "items": [_public_college(c) for c in res[start:start + limit]]}


@app.get("/api/phase1/colleges/{college_id}", include_in_schema=False)
def college_detail(college_id: str):
    details = _json("college_details.json")
    d = details.get(college_id)
    if not d:
        raise HTTPException(404, "College not found")
    return d


@app.get("/phase1", include_in_schema=False)
@app.get("/phase1/{subpath:path}", include_in_schema=False)
def phase1_page(subpath: str = ""):
    if subpath:
        try:
            target = (WEB_PHASE1 / subpath).resolve()
            if target.is_file() and str(target).startswith(str(WEB_PHASE1) + os.sep):
                return FileResponse(target)
        except OSError:
            pass
    return FileResponse(WEB_PHASE1 / "index.html")
