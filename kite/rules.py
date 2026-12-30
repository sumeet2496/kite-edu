"""Rules engine: plain code, not AI. Decides which exams and colleges fit a student
and why, gives chance bands from past cut-offs, and builds the two-year route plan."""
import datetime as dt
import json

from . import catalog, db

TODAY = lambda: dt.date.today()

GOAL_EXAMS = {
    "technology": ["cuet-ug", "mah-bba-bca-cet", "ipu-cet", "set-symbiosis", "bitsat", "mht-cet"],
    "health-sciences": ["cuet-ug", "mht-cet", "kcet", "wbjee"],
    "engineering": ["jee-main", "jee-advanced", "mht-cet", "bitsat", "plaksha"],
    "medicine": ["neet-ug"],
    "pharmacy": ["mht-cet", "neet-ug", "cuet-ug"],
    "law": ["clat", "cuet-ug"],
    "design": ["uceed", "nid-dat", "nift"],
    "management": ["ipmat-indore", "cuet-ug"],
    "liberal-arts": ["ashoka", "flame", "krea", "cuet-ug"],
    "science": ["cuet-ug", "jee-main", "neet-ug"],
    "commerce": ["cuet-ug", "ipmat-indore"],
    "agriculture": ["cuet-ug", "mht-cet"],
    "education": ["ncet", "cuet-ug"],
    "hospitality": ["nchm-jee"],
    "aviation": [],
    "public-service": ["cuet-ug"],
    "sports": ["cuet-ug"],
}

from .data_more import GOAL_EXAMS_MORE  # noqa: E402
from .exams_more import GOALS as _EXAM_GOALS  # noqa: E402
for _g, _ex in list(GOAL_EXAMS_MORE.items()) + list(_EXAM_GOALS.items()):
    GOAL_EXAMS.setdefault(_g, []).extend(e for e in _ex if e not in GOAL_EXAMS[_g])

STREAM_SUBJECTS = {
    "PCM": ["Physics", "Chemistry", "Mathematics", "English"],
    "PCB": ["Physics", "Chemistry", "Biology", "English"],
    "PCMB": ["Physics", "Chemistry", "Mathematics", "Biology", "English"],
    "Commerce": ["Accountancy", "Business Studies", "Economics", "English"],
    "Humanities": ["History", "Political Science", "English"],
}


def admission_year(student):
    """Year the student joins college (exam year)."""
    today = TODAY()
    base = today.year + (1 if today.month >= 6 else 0)   # academic year starts ~June
    cl = student.get("class_level") or 12
    return base + max(0, 12 - cl) if cl <= 12 else today.year + (1 if today.month >= 6 else 0)


def _profile(student):
    p = dict(student)
    p["subjects"] = db.jload(student.get("subjects"), None) or STREAM_SUBJECTS.get(student.get("stream") or "", [])
    p["goals"] = db.jload(student.get("goals"), []) or []
    p["scores"] = db.jload(student.get("scores"), {}) or {}
    return p


def _cat_keys(p):
    keys = [p.get("category") or "GEN"]
    if p.get("pwd"):
        keys.insert(0, "PWD")
    return keys


def _sub_year(s, year):
    return (s.replace("{year}", str(year)).replace("{year-25}", str(year - 25))
            .replace("{year-24}", str(year - 24)).replace("{year-20}", str(year - 20)))


def eval_cond(cond, p, year):
    """Returns (status, message). status in pass / fail / unknown / warn."""
    f = cond["field"]
    val = p.get(f)
    soft = cond.get("soft")
    if "has_all" in cond:
        missing = [x for x in cond["has_all"] if x not in (val or [])]
        if not val:
            return "unknown", "subjects not given yet"
        return ("pass", "has " + ", ".join(cond["has_all"])) if not missing else ("fail", "missing subject(s): " + ", ".join(missing))
    if "has_any" in cond:
        ok = any(x in (val or []) for x in cond["has_any"])
        return ("pass", "") if ok else ("fail", f"{f} does not include {', '.join(cond['has_any'])}")
    if "in" in cond:
        if val is None:
            return "unknown", f"{f} not given"
        return ("pass", "") if val in cond["in"] else ("fail", f"{f} must be one of {', '.join(cond['in'])}")
    if "eq" in cond:
        if val in (None, ""):
            return "unknown", f"{f} not given"
        if val == cond["eq"]:
            return "pass", f"{f} is {val}"
        return ("warn" if soft else "fail"), f"{f} is {val}, rule expects {cond['eq']}"
    if "gte" in cond and f != "age_on":
        need = cond["gte"]
        for k in _cat_keys(p):
            if k in cond.get("by_category", {}):
                need = cond["by_category"][k]
                break
        if val in (None, ""):
            return "unknown", f"needs {need}% in {f.replace('_', ' ')} (not entered yet)"
        if float(val) >= need:
            return "pass", f"{f.replace('_', ' ')} {val}% meets {need}%"
        gap = round(need - float(val), 1)
        return ("warn" if soft else "fail"), f"{f.replace('_', ' ')} {val}% is {gap} below the {need}% needed"
    if "lte" in cond:
        if val in (None, ""):
            return "unknown", f"{f} not given"
        return ("pass", "") if float(val) <= cond["lte"] else (("warn" if soft else "fail"), f"{f} above {cond['lte']}")
    if f == "age_on":
        if not p.get("dob"):
            return "unknown", "date of birth not given"
        on = dt.date.fromisoformat(_sub_year(cond["date"], year))
        dob = dt.date.fromisoformat(p["dob"])
        age = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
        return ("pass", f"age {age} on {on}") if age >= cond["gte"] else ("fail", f"age {age} on {on}, needs {cond['gte']}")
    if f == "dob" and "on_or_after" in cond:
        if not p.get("dob"):
            return "unknown", "date of birth not given"
        limit = dt.date.fromisoformat(_sub_year(cond["on_or_after"], year))
        for k in _cat_keys(p):
            if k in cond.get("relax_years", {}):
                limit = limit.replace(year=limit.year - cond["relax_years"][k])
                break
        dob = dt.date.fromisoformat(p["dob"])
        return ("pass", f"born on/after {limit}") if dob >= limit else ("fail", f"must be born on or after {limit}")
    return "unknown", f"rule on {f} not evaluated"


def eval_rule(rule, p, year):
    results = [eval_cond(c, p, year) for c in rule.get("all", [])]
    statuses = [r[0] for r in results]
    if "fail" in statuses:
        overall = "not_eligible"
    elif "unknown" in statuses:
        overall = "likely" if p.get("class_level", 12) <= 12 else "unknown"
    elif "warn" in statuses:
        overall = "eligible_with_conditions"
    else:
        overall = "eligible"
    return overall, [m for s, m in results if m]


def check_eligibility(student, exam_ids=None):
    """Which exams fit, with reasons and the official source for each rule."""
    p = _profile(student)
    year = admission_year(student)
    exams = db.q("SELECT * FROM exams WHERE status='approved' ORDER BY name")
    out = []
    for e in exams:
        if exam_ids and e["id"] not in exam_ids:
            continue
        rules = db.q("SELECT * FROM eligibility_rules WHERE target_type='exam' AND target_id=?", (e["id"],))
        status, reasons, sources = "eligible", [], [e["official_url"]]
        for r in rules:
            st, msgs = eval_rule(json.loads(r["rule"]), p, year)
            reasons += msgs
            sources.append(r["source_url"])
            order = ["not_eligible", "unknown", "likely", "eligible_with_conditions", "eligible"]
            if order.index(st) < order.index(status):
                status = st
        relevant = (not p["goals"]) or any(e["id"] in GOAL_EXAMS.get(g, []) for g in p["goals"])
        out.append({"exam_id": e["id"], "name": e["name"], "status": status, "matches_goals": relevant,
                    "reasons": reasons, "rule_summary": e["eligibility_summary"],
                    "sources": sorted(set(sources)), "data_is_sample": bool(e["is_sample"])})
    out.sort(key=lambda x: (not x["matches_goals"], x["status"] == "not_eligible", x["name"]))
    return {"admission_year": year, "results": out}


def route_eligibility(p, route, year):
    rules = db.q("SELECT * FROM eligibility_rules WHERE target_type='college_route' AND target_id=?", (route,))
    msgs, status = [], "eligible"
    for r in rules:
        st, m = eval_rule(json.loads(r["rule"]), p, year)
        msgs += m
        if st == "not_eligible":
            status = "not_eligible"
        elif st in ("eligible_with_conditions", "likely", "unknown") and status == "eligible":
            status = st
    return status, msgs


def student_metric(p, exam_id, metric):
    s = (p.get("scores") or {}).get(exam_id) or {}
    if metric == "rank":
        return s.get("category_rank") if (p.get("category") not in (None, "GEN") and s.get("category_rank")) else s.get("rank")
    if metric == "percentile":
        return s.get("percentile")
    if metric == "score":
        return s.get("score")
    return None


def chance_band(metric, value, closing_last_round, closing_first_round):
    """safe / target / reach / unlikely, from last year's cut-offs. Never a promise."""
    if value is None or closing_last_round is None:
        return "unknown"
    if metric == "rank":
        if value <= closing_first_round * 0.85:
            return "safe"
        if value <= closing_last_round:
            return "target"
        if value <= closing_last_round * 1.2:
            return "reach"
        return "unlikely"
    # higher is better
    margin = value - closing_last_round
    span = 1.0 if metric == "percentile" else 15
    if value >= closing_first_round + span * 0.3:
        return "safe"
    if margin >= 0:
        return "target"
    if margin >= -span:
        return "reach"
    return "unlikely"


def last_year_cutoffs(course_id, category, year=None, home_state=None, female_ok=False):
    """Latest year's closing ranks for a category. For home/other-state quotas (NITs), pick the
    quota that applies to the student: home_state=True/False; None prefers other-state."""
    year = year or (db.q1("SELECT MAX(year) AS y FROM cutoffs WHERE course_id=?", (course_id,)) or {}).get("y")
    rows = db.q("SELECT * FROM cutoffs WHERE course_id=? AND category=? AND year=? ORDER BY round", (course_id, category, year))
    quotas = {r["quota"] for r in rows}
    if quotas & {"HS", "OS"}:
        want = "HS" if (home_state and "HS" in quotas) else "OS"
        rows = [r for r in rows if r["quota"] in (want, "AI")]
    # gender pools (JoSAA): everyone competes in Gender-Neutral; women may also use the Female-only pool,
    # so for them take whichever closed later in each round
    neutral = [r for r in rows if (r.get("gender_pool") or "Gender-Neutral") == "Gender-Neutral"]
    female = [r for r in rows if r.get("gender_pool") == "Female-only"]
    if female_ok and female:
        pct = ((db.q1("SELECT metric FROM courses WHERE id=?", (course_id,)) or {}).get("metric") == "percentile")
        easier = (lambda a, b: a < b) if pct else (lambda a, b: a > b)  # lower percentile / higher rank = easier
        best = {}
        for r in neutral + female:
            k = (r["round"], r["quota"])
            if k not in best or easier(r["closing_rank"] or 0, best[k]["closing_rank"] or 0):
                best[k] = r
        rows = sorted(best.values(), key=lambda r: r["round"])
    else:
        rows = neutral
    return year, rows


def college_matches(student, goal=None, max_fee=None, limit=60, include_unrated=False, cutoff_year=None):
    """Courses that fit the student's level. Rank-based courses appear only when Kite has evidence of
    the student's calibre (real result, logged full mocks, or the diagnostic); see calibre.py."""
    from . import calibre
    p = _profile(student)
    year = admission_year(student)
    goals = [goal] if goal else (p["goals"] or list(GOAL_EXAMS))
    cat = p.get("category") or "GEN"
    rows = db.q("""SELECT c.*, co.name AS college, co.city, co.state, co.type, co.nirf_rank, co.website, co.is_sample AS college_sample
                   FROM courses c JOIN colleges co ON co.id=c.college_id""")
    elig = {r["exam_id"]: r for r in check_eligibility(student)["results"]}
    out = []
    budget = max_fee if max_fee is not None else p.get("budget_lakh")
    prefs = db.jload(student.get("prefs"), {}) or {}
    want_type, where = prefs.get("college_type"), prefs.get("where")

    def preferred(r):  # matches the type/location the student asked for at sign-up
        ok, t = True, (r["type"] or "").lower()
        private = "private" in t or "deemed" in t
        if want_type == "government":
            ok = not private
        elif want_type == "private":
            ok = private
        if where == "home" and p.get("domicile_state"):
            ok = ok and r["state"] == p["domicile_state"]
        return ok
    subjects = set(p.get("subjects") or [])
    needs = {"engineering": "Mathematics", "architecture": "Mathematics", "medicine": "Biology"}  # e.g. no B.Tech seat without Class 12 Maths
    for r in rows:
        if r["exam_id"] in catalog.EXCLUDED_EXAMS:
            continue
        if r["goal"] not in goals:
            continue
        if subjects and needs.get(r["goal"]) and needs[r["goal"]] not in subjects:
            continue
        exam_status = elig.get(r["exam_id"], {}).get("status", "unknown")
        if exam_status == "not_eligible":
            continue
        rstatus, rmsgs = route_eligibility(p, r["route"], year)
        if rstatus == "not_eligible":
            continue
        home = p.get("domicile_state") == r["state"]
        fem = p.get("gender") == "F"
        cy, cuts = last_year_cutoffs(r["id"], cat, year=cutoff_year, home_state=home, female_ok=fem)
        vs_general = False
        if not cuts and cat != "GEN":  # no cut-off published for the category: compare overall rank with the General cut-off
            cy, cuts = last_year_cutoffs(r["id"], "GEN", year=cutoff_year, home_state=home, female_ok=fem)
            vs_general = bool(cuts)
        val = student_metric(dict(p, category="GEN") if vs_general else p, r["exam_id"], r["metric"])
        basis, rng = ("result" if val is not None else None), None
        if val is None and r["metric"] != "holistic" and student.get("id"):
            est = calibre.value_for(student, r["exam_id"], r["metric"], crl=vs_general)
            if est:
                lo, val, hi, basis = est
                rng = [lo, hi]
        if val is None and r["metric"] != "holistic" and not include_unrated:
            continue  # no evidence of the student's level: don't guess (and don't show IIT Bombay to everyone)
        band = "holistic" if r["metric"] == "holistic" else (
            chance_band(r["metric"], val, cuts[-1]["closing_rank"], cuts[0]["closing_rank"]) if cuts else "unknown")
        if rng and cuts and band in ("safe", "target"):  # only call it safe if even the pessimistic end holds
            worst = chance_band(r["metric"], rng[0], cuts[-1]["closing_rank"], cuts[0]["closing_rank"])
            if band == "safe" and worst not in ("safe",):
                band = "target"
        over_budget = bool(budget and r["fee_lakh_per_year"] and r["fee_lakh_per_year"] > budget)
        out.append({
            "course_id": r["id"], "college_id": r["college_id"], "college": r["college"], "course": r["name"], "goal": r["goal"],
            "city": r["city"], "state": r["state"], "type": r["type"], "nirf_rank": r["nirf_rank"], "route": r["route"],
            "exam_id": r["exam_id"], "metric": r["metric"],
            "fee_lakh_per_year": r["fee_lakh_per_year"], "fee_note": r.get("fee_note"), "fee_source": r.get("fee_source"), "over_budget": over_budget,
            "your_value": round(val, 2) if isinstance(val, float) else val, "your_range": rng, "basis": basis, "last_year": cy,
            "vs_general_cutoff": vs_general,
            "quota": cuts[-1]["quota"] if cuts else None,
            "pool": cuts[-1].get("gender_pool") if cuts else None,
            "last_round": cuts[-1]["round"] if cuts else None,
            "closing_round1": cuts[0]["closing_rank"] if cuts else None,
            "closing_last_round": cuts[-1]["closing_rank"] if cuts else None,
            "chance": band, "route_notes": rmsgs, "website": r["website"],
            "cutoff_source": cuts[0]["source_url"] if cuts else r["website"],
            "data_is_sample": bool(cuts and cuts[0]["is_sample"]),
            "preferred": preferred(r),
        })
    order = {"safe": 0, "target": 1, "reach": 2, "holistic": 3, "unknown": 4, "unlikely": 5}
    out.sort(key=lambda x: (order.get(x["chance"], 9), not x["preferred"], x["over_budget"], x["nirf_rank"] or 999))
    return out[:limit]


FIELD_GOAL = {
    "Engineering": "engineering", "Medicine": "medicine", "Law": "law", "Design": "design", "Management": "management",
    "Humanities": "liberal-arts", "Media": "liberal-arts", "Education": "liberal-arts", "Science": "science",
    "Commerce": "commerce", "Hospitality": "management",
}


def student_goals(student, include_shortlist=True):
    """Combined goals from profile + shortlisted courses (and saved colleges)."""
    from . import catalog
    goals = set(db.jload(student.get("goals"), []) or [])
    if include_shortlist and student.get("id"):
        for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (student["id"],)):
            p = catalog.PATH_BY_ID.get(r["path_id"]) or {}
            goals |= {g for k, g in FIELD_GOAL.items() if k in p.get("field", "")}
            if "Pharm" in p.get("name", ""):
                goals.add("pharmacy")
        for r in db.q("SELECT DISTINCT c.goal FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id WHERE sc.student_id=?", (student["id"],)):
            if r["goal"]:
                goals.add(r["goal"])
    return sorted(goals)


def _is_private_type(ctype):
    t = (ctype or "").lower()
    return "private" in t or "deemed" in t


def _college_type_category(ctype):
    t = (ctype or "").lower()
    if _is_private_type(t):
        return "private"
    if "state" in t:
        return "state"
    return "government"


def eligible_colleges(student, q=None, goal=None, exam=None, state=None, college_type=None, chance=None,
                      max_fee=None, sort="nirf", page=1, limit=50, all_goals=False, college_id=None, cutoff_year=None):
    """Complete filterable list of colleges & courses the student is eligible for (works before and after mocks)."""
    from . import calibre
    goals = list(GOAL_EXAMS) if all_goals else ([goal] if goal else (student_goals(student) or list(GOAL_EXAMS)))
    s2 = dict(student, goals=json.dumps(goals))
    rows = college_matches(s2, max_fee=max_fee, limit=None, include_unrated=True, cutoff_year=cutoff_year)
    exam_names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
    for r in rows:
        r["exam_name"] = exam_names.get(r["exam_id"], r["exam_id"] or r["route"])

    goal_counts, exam_counts, state_counts, chance_counts, type_counts = {}, {}, {}, {}, {"government": 0, "state": 0, "private": 0}
    for r in rows:
        goal_counts[r["goal"]] = goal_counts.get(r["goal"], 0) + 1
        if r["exam_id"]:
            exam_counts[r["exam_id"]] = exam_counts.get(r["exam_id"], 0) + 1
        if r["state"]:
            state_counts[r["state"]] = state_counts.get(r["state"], 0) + 1
        chance_counts[r["chance"]] = chance_counts.get(r["chance"], 0) + 1
        tk = _college_type_category(r["type"])
        type_counts[tk] += 1

    filtered = rows
    if goal and all_goals:
        filtered = [r for r in filtered if r["goal"] == goal]
    if college_id:
        filtered = [r for r in filtered if r["college_id"] == college_id]
    if exam:
        filtered = [r for r in filtered if r["exam_id"] == exam]
    if state:
        filtered = [r for r in filtered if r["state"] == state]
    if college_type in ("government", "state", "private"):
        filtered = [r for r in filtered if _college_type_category(r["type"]) == college_type]
    if chance:
        filtered = [r for r in filtered if r["chance"] == chance]
    if q:
        ql = q.strip().lower()
        filtered = [r for r in filtered if ql in f"{r['college']} {r['city'] or ''} {r['state'] or ''} {r['course']} {r['route'] or ''} {r['exam_name'] or ''}".lower()]

    chance_order = {"safe": 0, "target": 1, "reach": 2, "holistic": 3, "unknown": 4, "unlikely": 5}
    if sort == "chance":
        filtered.sort(key=lambda x: (chance_order.get(x["chance"], 9), not x["preferred"], x["over_budget"], x["nirf_rank"] or 9999))
    elif sort == "cutoff":
        filtered.sort(key=lambda x: (x["closing_last_round"] is None,
                                     (-x["closing_last_round"] if x["metric"] == "percentile" else x["closing_last_round"]) if x["closing_last_round"] is not None else 0,
                                     x["nirf_rank"] or 9999))
    elif sort == "fee":
        filtered.sort(key=lambda x: (x["fee_lakh_per_year"] is None, x["fee_lakh_per_year"] or 9999, x["nirf_rank"] or 9999))
    elif sort == "name":
        filtered.sort(key=lambda x: (x["college"].lower(), x["course"].lower()))
    else:  # nirf / top colleges first
        filtered.sort(key=lambda x: (x["nirf_rank"] is None, x["nirf_rank"] or 9999, not x["preferred"],
                                     chance_order.get(x["chance"], 9), x["college"], x["course"]))

    page = max(1, int(page or 1))
    limit = max(1, min(200, int(limit or 50)))
    total = len(filtered)
    start = (page - 1) * limit
    has_level = calibre.summary(student)["has_signal"] if student.get("id") else False
    return {
        "items": filtered[start:start + limit],
        "total": total,
        "total_eligible": len(rows),
        "page": page,
        "limit": limit,
        "has_more": start + limit < total,
        "has_level": has_level,
        "domicile_state": student.get("domicile_state"),
        "facets": {
            "goals": [{"id": g, "count": goal_counts[g]} for g in sorted(goal_counts, key=lambda k: -goal_counts[k])],
            "exams": [{"id": eid, "name": exam_names.get(eid, eid), "count": n} for eid, n in sorted(exam_counts.items(), key=lambda x: -x[1])],
            "states": [{"state": st, "count": n} for st, n in sorted(state_counts.items(), key=lambda x: (-x[1], x[0]))],
            "types": [{"id": k, "count": v} for k, v in type_counts.items() if v],
            "cutoff_years": [{"year": y} for y in db.q("SELECT DISTINCT year FROM cutoffs WHERE year IS NOT NULL ORDER BY year DESC", ())],
            "chances": [{"id": c, "count": chance_counts[c]} for c in ("safe", "target", "reach", "holistic", "unknown", "unlikely") if chance_counts.get(c)],
        },
    }


def route_plan(student):
    """Two-year plan: milestones from today to college joining, from verified dates and fixed journey steps."""
    year = admission_year(student)
    elig = check_eligibility(student)
    chosen = [r["exam_id"] for r in elig["results"] if r["exam_id"] not in catalog.EXCLUDED_EXAMS
              and r["matches_goals"] and r["status"] != "not_eligible"]
    my = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (student["id"],))
          if r["exam_id"] not in catalog.EXCLUDED_EXAMS] if student.get("id") else []
    exam_ids = sorted(set(chosen) | set(my))
    events = get_calendar(exam_ids)
    milestones = [
        {"when": "Start here", "title": "Explore career paths and compare courses", "why": "Use your interests, subjects and priorities to shortlist options"},
        {"when": "Before applying", "title": "Check each college's official requirements", "why": "Entry routes, documents and dates vary by course and institution"},
        {"when": "After selection", "title": "Review the official offer and joining steps", "why": "Confirm fees, verification and deadlines with the college"},
    ]
    return {"admission_year": year, "exams": exam_ids, "eligibility": elig["results"], "events": events,
            "milestones": milestones}


def get_calendar(exam_ids, from_date=None):
    if not exam_ids:
        return []
    marks = ",".join("?" * len(exam_ids))
    rows = db.q(f"""SELECT ev.*, e.name AS exam_name FROM exam_events ev JOIN exams e ON e.id=ev.exam_id
                    WHERE ev.exam_id IN ({marks}) AND e.status='approved' ORDER BY ev.date""", tuple(exam_ids))
    if from_date:
        rows = [r for r in rows if (r["end_date"] or r["date"]) >= from_date]
    for r in rows:
        r["confirmed"] = bool(r["confirmed"])
        r["label"] = "Confirmed in official notice" if r["confirmed"] else "Expected from past years — not yet confirmed"
    return rows


def scholarship_matches(student):
    p = _profile(student)
    out = []
    for s in db.q("SELECT * FROM scholarships ORDER BY deadline"):
        st, msgs = eval_rule(json.loads(s["eligibility"]), p, admission_year(student))
        if st != "not_eligible":
            out.append({**s, "status": st, "reasons": msgs, "confirmed": bool(s["confirmed"])})
    return out
