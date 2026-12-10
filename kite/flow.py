"""The step-by-step flow on the dashboard. One step at a time, each unlocking the next:

  Class 11-12 / drop year:
    interests -> shortlist courses -> pick exams -> colleges for those exams -> study plan
    -> check your level (mocks, only once an exam is near or colleges are saved) -> documents -> forms -> exam day -> results
  A step stays locked until the one before it is finished, so a student who is still choosing isn't shown prep.
  Class 10:
    interests -> choose a stream -> board exam plan -> Class 11 admission -> head start (optional)

The dashboard shows the current step with everything needed to finish it right there (shortlist buttons,
exam suggestions, a mock score box, colleges to save...). Students can skip a step; it comes back later."""
import datetime as dt

from . import after10, calibre, catalog, db, documents, prep, rules

STEPS = [
    ("interests", "Tell Kite what you enjoy", "So it can suggest courses that fit you"),
    ("shortlist", "Shortlist the courses you like", "B.Tech, MBBS, BBA, law… as many as you like"),
    ("colleges", "Your college list", "Kite builds it from your courses and keeps it updated; it tracks the entrance exams these colleges need"),
    ("plan", "Make your study plan", "One plan for all your exams, week by week"),
    ("documents", "Get your documents ready", "Some certificates take weeks"),
    ("forms", "Fill your application forms", "Before each deadline"),
    ("exam_day", "Exam day", "Admit card, centre and last-week revision"),
    ("results", "Results and counselling", "Your real rank, choice list and seat"),
]
STEPS_10 = [
    ("interests", "Tell Kite what you enjoy", "So it can suggest a stream that fits you"),
    ("stream", "Choose your stream", "Science, Commerce, Humanities, diploma or ITI"),
    ("boards", "Plan for your board exams", "A revision plan for Class 10"),
    ("admission", "Class 11 admission", "Your school or state process, and documents"),
    ("headstart", "Get a head start", "Olympiads and scholarships (optional)"),
]


def _prefs(s):
    return db.jload(s.get("prefs"), {}) or {}


def _status_rank(status):
    order = ["planned", "form_started", "submitted", "admit_card", "appeared", "result", "offer", "accepted", "joined"]
    return order.index(status) if status in order else -1


def compute(s):
    sid = s["id"]
    prefs = _prefs(s)
    skipped = set(prefs.get("flow_skipped") or [])
    ten = (s.get("class_level") or 12) <= 10
    interests = db.jload(s.get("interests"), []) or []
    goals = db.jload(s.get("goals"), []) or []
    if ten:
        picks = prefs.get("stream_picks") or []
        done10 = set(prefs.get("class10_done") or [])
        done = {"interests": bool(interests), "stream": bool(picks or s.get("stream")), "boards": "boards" in done10,
                "admission": "admission" in done10, "headstart": "headstart" in done10 or bool(db.q1("SELECT 1 FROM student_exams WHERE student_id=?", (sid,)))}
        steps = STEPS_10
    else:
        shortlist = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))]
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))]
        apps = {r["exam_id"]: r["status"] for r in db.q("SELECT exam_id, status FROM applications WHERE student_id=? AND exam_id IS NOT NULL", (sid,))}
        vs = documents.vault(s)["summary"] if s.get("consent_status") == "granted" else {"mandatory_total": 0, "mandatory_ready": 0}
        saved = db.q1("SELECT COUNT(*) n FROM saved_colleges WHERE student_id=?", (sid,))["n"]
        best = max([_status_rank(v) for v in apps.values()] or [-1])
        done = {
            "interests": bool(interests or goals),
            "shortlist": len(shortlist) >= 1 and bool(prefs.get("shortlist_confirmed") or prefs.get("colleges_confirmed")),
            "colleges": saved >= 3 and bool(prefs.get("colleges_confirmed")), "plan": bool(prep.current_plan(sid)),
            "documents": vs["mandatory_total"] > 0 and vs["mandatory_ready"] >= vs["mandatory_total"],
            "forms": bool(apps) and all(_status_rank(v) >= 2 for v in apps.values()),
            "exam_day": best >= 4, "results": best >= 6,
        }
        steps = STEPS
    later = set()  # (mock scores are no longer a step: Autopilot reads them in the background and adapts the plan and the path)
    out = [{"id": k, "title": t, "why": w, "done": bool(done[k]), "skipped": k in skipped and not done[k], "later": k in later} for k, t, w in steps]
    current = next((x for x in out if not x["done"] and not x["skipped"] and not x["later"]), None) or next((x for x in out if not x["done"] and not x["later"]), None)
    ci = out.index(current) if current else len(out)
    for i, x in enumerate(out):  # one step at a time: everything after the current step stays locked
        x["state"] = "done" if x["done"] else ("current" if i == ci else ("later" if x["later"] else ("skipped" if x["skipped"] and i < ci else "locked")))
    return {"steps": out, "current": current["id"] if current else None, "stage": ci, "done": sum(1 for x in out if x["done"]), "total": len(out),
            "panel": panel(s, current["id"]) if current else {"kind": "done"}, "class10": ten,
            "reached": [x["id"] for x in out[:ci + 1]]}


def panel(s, step):
    """Everything the dashboard needs to finish this step in place."""
    sid = s["id"]
    if step == "interests":
        return {"kind": "interests", "interests": catalog.INTEREST_LABELS, "goals": ["engineering", "medicine", "pharmacy", "law", "design", "management",
                                                                                   "liberal-arts", "science", "commerce"]}
    if step == "shortlist":
        tags = db.jload(s.get("interests"), []) or []
        goals = db.jload(s.get("goals"), []) or []
        short = {r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))}
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        opts = catalog.options_for(s.get("stream"), tags, goals)
        opts = sorted(opts, key=lambda o: (not (o["id"] in short), -o.get("match", 0), o["name"]))  # every course for the stream; shortlist as many as you like
        return {"kind": "shortlist", "count": len(short), "options": [
            {"id": o["id"], "name": o["name"], "field": o["field"], "duration": o["duration"], "careers": o["careers"][:3],
             "exams": [names.get(e, e) for e in o["exams"][:3]], "shortlisted": o["id"] in short, "fit": o.get("match", 0) > 0} for o in opts]}
    if step == "exams":
        short = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))]
        elig = {r["exam_id"]: r for r in rules.check_eligibility(s)["results"]}
        want = []
        for p in short:
            for e in (catalog.PATH_BY_ID.get(p) or {}).get("exams", []):
                if e not in want:
                    want.append(e)
        for g in db.jload(s.get("goals"), []) or []:
            for e in rules.GOAL_EXAMS.get(g, [])[:4]:
                if e not in want:
                    want.append(e)
        today = dt.date.today().isoformat()
        out = []
        for e in want[:10]:
            r = elig.get(e)
            if not r or r["status"] == "not_eligible":
                continue
            ev = db.q1("SELECT title, COALESCE(end_date, date) d FROM exam_events WHERE exam_id=? AND COALESCE(end_date, date) >= ? ORDER BY d LIMIT 1", (e, today))
            out.append({"id": e, "name": r["name"], "status": r["status"], "next": ev, "for": [catalog.PATH_BY_ID[p]["name"] for p in short
                                                                                            if e in (catalog.PATH_BY_ID.get(p) or {}).get("exams", [])][:2]})
        return {"kind": "exams", "exams": out}
    if step == "level":
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))]
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        mockable = [{"id": e, "name": names.get(e, e), "max": calibre.MODELS[e]["max"]} for e in exams if e in calibre.MODELS]
        return {"kind": "level", "exams": mockable, "diagnostic": calibre.diagnostic_track(s)}
    if step == "colleges":
        cands = college_candidates(s)
        mine = db.q("""SELECT sc.course_id, sc.bucket, sc.added_by, c.name course, c.exam_id, c.route, co.name college, co.city, co.state
                       FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id JOIN colleges co ON co.id=c.college_id
                       WHERE sc.student_id=? ORDER BY sc.added_at""", (sid,))
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        tracked = {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))}
        needed = []
        for r in mine:
            if r["exam_id"] and r["exam_id"] not in needed and r["exam_id"] in names:
                needed.append(r["exam_id"])
        return {"kind": "colleges", "saved": len(mine), "mine": mine, "colleges": cands[:8], "level_known": calibre.summary(s)["has_signal"],
                "exams": [{"id": e, "name": names[e], "tracked": e in tracked} for e in needed]}
    if step == "plan":
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,)) if r["exam_id"] in prep.SYLLABUS]
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        return {"kind": "plan", "exams": [{"id": e, "name": names.get(e, e), "date": prep.next_exam_date(e)} for e in exams],
                "hours": _prefs(s).get("study_hours") or 4}
    if step == "documents":
        items = [i for i in documents.vault(s)["items"] if i["mandatory"] and i["status"] != "ready"][:5]
        return {"kind": "documents", "items": [{k: i[k] for k in ("doc_type", "label", "status", "why", "next_deadline", "how_to_get", "urgent")} for i in items]}
    if step == "forms":
        from . import autofill
        forms = [f for f in (autofill.readiness(s, r["exam_id"]) for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))) if f]
        forms = [f for f in forms if _status_rank((f.get("application") or {}).get("status")) < 2]
        forms.sort(key=lambda f: (f["deadline"] or {}).get("date") or "9999")
        return {"kind": "forms", "forms": [{k: f[k] for k in ("exam_id", "exam", "percent", "deadline", "official_url")} | {"missing": [m["label"] for m in f["missing"]][:3]} for f in forms[:4]]}
    if step in ("exam_day", "results"):
        rows = db.q("""SELECT a.exam_id, e.name, a.status FROM applications a JOIN exams e ON e.id=a.exam_id WHERE a.student_id=?""", (sid,))
        return {"kind": step, "exams": rows}
    if step == "stream":
        return {"kind": "stream", "options": [{k: o[k] for k in ("id", "name", "icon", "years", "why", "caution", "picked", "suits")} for o in after10.recommend(s)[:5]]}
    if step in ("boards", "admission", "headstart"):
        key, title, why, tab = next(c for c in after10.CHECKLIST if c[0] == step)
        return {"kind": "check", "key": key, "title": title, "why": why}
    return {"kind": "done"}


def skip(s, step):
    p = _prefs(s)
    sk = sorted(set(p.get("flow_skipped") or []) | {step})
    from . import tools
    tools.update_profile_fields(s["id"], {"prefs": {"flow_skipped": sk}})


FIELD_GOAL = {"Engineering": "engineering", "Medicine": "medicine", "Law": "law", "Design": "design", "Management": "management",
              "Humanities": "liberal-arts", "Media": "liberal-arts", "Education": "liberal-arts", "Science": "science", "Commerce": "commerce",
              "Hospitality": "management"}


def college_candidates(s):
    """Colleges for the courses the student shortlisted: the courses' entrance exams decide which colleges count,
    plus merit and own-test colleges in the same fields. Not yet saved, best first."""
    import json as _json
    from .features import branch_match
    sid = s["id"]
    saved = {r["course_id"] for r in db.q("SELECT course_id FROM saved_colleges WHERE student_id=?", (sid,))}
    exams, goals = set(), set(db.jload(s.get("goals"), []) or [])
    for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,)):
        p = catalog.PATH_BY_ID.get(r["path_id"]) or {}
        exams |= set(p.get("exams") or [])
        goals |= {g for k, g in FIELD_GOAL.items() if k in p.get("field", "")}
        if "Pharm" in p.get("name", ""):
            goals.add("pharmacy")
    exams |= {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))}
    s2 = dict(s, goals=_json.dumps(sorted(goals)))
    m = [r for r in rules.college_matches(s2, limit=5000, include_unrated=True)
         if (r["exam_id"] in exams or r["route"] in ("College merit", "Private") or r["metric"] == "holistic")
         and r["course_id"] not in saved and r["chance"] != "unlikely"]
    branches = _prefs(s).get("branches") or []
    if branches:
        m = [r for r in m if branch_match(r["course"], branches)] or m
    home = s.get("domicile_state")
    seen, rows = set(), []
    order = {"target": 0, "safe": 1, "reach": 2}
    for r in sorted(m, key=lambda x: (not x["preferred"], order.get(x["chance"], 3), x["state"] != home, x["nirf_rank"] or 999)):
        if r["college"] in seen:
            continue
        seen.add(r["college"])
        rows.append({k: r[k] for k in ("course_id", "college", "course", "city", "state", "chance", "closing_last_round", "last_year", "metric",
                                       "fee_lakh_per_year", "nirf_rank", "exam_id", "quota", "route")})
        if len(rows) >= 12:
            break
    return rows


def confirm_colleges(s):
    from . import tools
    tools.update_profile_fields(s["id"], {"prefs": {"colleges_confirmed": True}})


def confirm_shortlist(s):
    from . import tools
    tools.update_profile_fields(s["id"], {"prefs": {"shortlist_confirmed": True}})
