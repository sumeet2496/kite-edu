"""Read-only public API endpoints for the Kite Phase 1 desktop web experience.

Serves strictly verified reference data from Kite's existing SQLite database,
keeping source_url links and confirmed flags intact (never inventing dates,
cut-offs, fees, or eligibility rules).
"""
from __future__ import annotations

import json
from fastapi import APIRouter, HTTPException

from . import catalog, db

router = APIRouter(prefix="/api/phase1", tags=["phase1"])

_EXCLUDED = tuple(sorted(catalog.EXCLUDED_EXAMS))
_EXCL_SQL = ",".join("?" for _ in _EXCLUDED)

# Map course goal keys to human-friendly editorial labels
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


@router.get("/catalog")
def get_catalog():
    """Return approved non-excluded exams (with events), scholarships, and filter facets."""
    exams = db.q(
        f"""SELECT id, name, body, category, description, fee, official_url,
                   eligibility_summary, documents, is_sample
            FROM exams
            WHERE status='approved' AND id NOT IN ({_EXCL_SQL})
            ORDER BY name""",
        _EXCLUDED,
    )
    events_rows = db.q(
        f"""SELECT id, exam_id, kind, title, date, end_date, confirmed, source_url
            FROM exam_events
            WHERE exam_id NOT IN ({_EXCL_SQL})
            ORDER BY date IS NULL, date""",
        _EXCLUDED,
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

    # Count linked courses/colleges per exam
    exam_counts = {
        r["exam_id"]: {"colleges": r["colleges"], "courses": r["courses"]}
        for r in db.q(
            f"""SELECT exam_id, COUNT(DISTINCT college_id) AS colleges, COUNT(*) AS courses
                FROM courses
                WHERE exam_id IS NOT NULL AND exam_id NOT IN ({_EXCL_SQL})
                GROUP BY exam_id""",
            _EXCLUDED,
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

    scholarships = db.q(
        """SELECT id, name, provider, amount, eligibility_text, deadline, confirmed, official_url
           FROM scholarships
           ORDER BY name"""
    )
    for sc in scholarships:
        sc["confirmed"] = bool(sc["confirmed"])

    states = [
        r["state"]
        for r in db.q(
            """SELECT DISTINCT state FROM colleges
               WHERE state IS NOT NULL AND TRIM(state) != ''
               ORDER BY state"""
        )
    ]
    college_types = [
        r["type"]
        for r in db.q(
            """SELECT DISTINCT type FROM colleges
               WHERE type IS NOT NULL AND TRIM(type) != ''
               ORDER BY type"""
        )
    ]
    goals = [
        {"id": r["goal"], "label": GOAL_LABELS.get(r["goal"], r["goal"].replace("-", " ").title()), "courses": r["n"]}
        for r in db.q(
            """SELECT goal, COUNT(*) AS n FROM courses
               WHERE goal IS NOT NULL AND TRIM(goal) != ''
               GROUP BY goal ORDER BY n DESC"""
        )
    ]

    totals = {
        "exams": len(enriched_exams),
        "colleges": (db.q1("SELECT COUNT(*) AS n FROM colleges") or {}).get("n", 0),
        "courses": (db.q1("SELECT COUNT(*) AS n FROM courses") or {}).get("n", 0),
        "scholarships": len(scholarships),
        "institutes": (db.q1("SELECT COUNT(*) AS n FROM institutes") or {}).get("n", 0),
        "cutoffs": (db.q1("SELECT COUNT(*) AS n FROM cutoffs") or {}).get("n", 0),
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


@router.get("/courses")
def list_courses(
    q: str = None,
    goal: str = None,
    exam: str = None,
    max_fee: float = None,
    limit: int = 80,
):
    """Return grouped academic programmes with real offering-college counts and exam routes."""
    where = [f"(c.exam_id IS NULL OR c.exam_id NOT IN ({_EXCL_SQL}))"]
    params = list(_EXCLUDED)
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
    rows = db.q(sql, tuple(params))
    items = []
    for r in rows:
        items.append({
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
        })
    return {"total": len(items), "items": items}


@router.get("/colleges")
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
    """Filterable, paginated directory over real colleges in Kite's database."""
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
    total = (db.q1(f"SELECT COUNT(*) AS n FROM colleges col WHERE {wsql}", tuple(params)) or {}).get("n", 0)

    order_map = {
        "nirf": "col.nirf_rank IS NULL, col.nirf_rank ASC, col.name ASC",
        "name": "col.name ASC",
        "fee": "min_fee IS NULL, min_fee ASC, col.name ASC",
        "courses": "course_count DESC, col.name ASC",
    }
    order_by = order_map.get(sort, order_map["nirf"])

    offset = (page - 1) * limit
    rows = db.q(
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


@router.get("/colleges/{college_id}")
def get_college(college_id: str):
    """Full college detail with real courses, fee notes, exam links, cutoffs source info, and scholarships."""
    col = db.q1(
        "SELECT id, name, city, state, type, nirf_rank, hostel, website, is_sample FROM colleges WHERE id = ?",
        (college_id,),
    )
    if not col:
        raise HTTPException(404, "College not found")

    courses = db.q(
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
        cu = db.q1(
            """SELECT year, round, category, quota, closing_rank, source_url, is_sample
               FROM cutoffs WHERE course_id = ? AND category = 'GEN'
               ORDER BY year DESC, round DESC LIMIT 1""",
            (c["id"],),
        )
        c["latest_cutoff"] = dict(cu) if cu else None

    scholarships = db.q(
        """SELECT id, name, provider, amount, eligibility_text, deadline, confirmed, official_url
           FROM scholarships ORDER BY name LIMIT 6"""
    )
    for sc in scholarships:
        sc["confirmed"] = bool(sc["confirmed"])

    return {
        "college": {**dict(col), "hostel": bool(col["hostel"]), "is_sample": bool(col["is_sample"])},
        "courses": [dict(c) for c in courses],
        "scholarships": scholarships,
    }
