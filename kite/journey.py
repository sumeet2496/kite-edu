"""The companion's spine: one journey from Class 11 to joining college, with progress
for each stage and the single most useful next step. Computed from the student's data,
so it updates itself as they use Kite."""
import datetime as dt

from . import catalog, db, documents, prep

STAGES = [
    ("discover", "Discover", "Find what fits you after Class 12"),
    ("choose", "Choose", "Compare careers, courses, colleges and entry routes"),
    ("prepare", "My progress", "Your admissions stage and preparation progress"),
    ("documents", "Documents", "Certificates ready and matching"),
    ("apply", "Apply", "Forms filled on time"),
    ("exams", "Exams & results", "Admit cards, exam day, results"),
    ("counselling", "Counselling", "Choice lists and seat allotment"),
    ("join", "Join college", "Fees, verification, hostel, scholarships"),
]


STAGES_10 = [
    ("know", "Know yourself", "What you enjoy and are good at"),
    ("stream", "Choose a stream", "Science, Commerce, Humanities or a diploma"),
    ("boards", "Board exams", "A revision plan for Class 10"),
    ("admission", "Class 11 admission", "Documents and your school or state process"),
    ("headstart", "Head start", "Olympiads, scholarships, skills (optional)"),
]


def compute_class10(s):
    from . import after10
    prefs = db.jload(s.get("prefs"), {}) or {}
    bg = prefs.get("background", {})
    picks = prefs.get("stream_picks") or []
    done = set(prefs.get("class10_done") or [])
    has_interests = bool(db.jload(s.get("interests"), []))
    pct = {
        "know": min(1, (0.5 if has_interests else 0) + (0.25 if bg.get("favourite_subjects") else 0) + (0.25 if s.get("marks_10") else 0)),
        "stream": 1 if s.get("stream") else (0.6 if picks else 0),
        "boards": 1 if "boards" in done else 0,
        "admission": 1 if "admission" in done else 0,
        "headstart": 1 if "headstart" in done else 0,
    }
    stages = [{"id": k, "name": n, "desc": d, "progress": round(pct[k], 2)} for k, n, d in STAGES_10]
    current = next((st for st in stages if st["progress"] < 0.75), stages[-1])
    actions = []
    if not has_interests:
        actions.append({"title": "Take the 1-minute interest quiz", "why": "Kite uses it to suggest the stream that fits you", "tab": "explore", "urgent": True})
    if not picks and not s.get("stream"):
        actions.append({"title": "Compare streams and shortlist 1–2", "why": "See subjects, workload and where each one leads", "tab": "explore"})
    for key, title, why, tab in after10.CHECKLIST[2:]:
        if key not in done:
            actions.append({"title": title, "why": why, "tab": tab, "check": key})
    top = after10.recommend(s)[:3]
    return {"stages": stages, "current": current["id"], "next_actions": actions[:5], "shortlist": [], "my_exams": [],
            "mocks": 0, "class10": True, "top_streams": [{"id": o["id"], "name": o["name"], "icon": o["icon"], "why": o["why"]} for o in top],
            "checklist": [{"id": k, "title": t, "why": w, "tab": tab,
                           "done": k in done or (k == "know" and pct["know"] >= 0.75) or (k == "stream" and pct["stream"] >= 0.6)}
                          for k, t, w, tab in after10.CHECKLIST]}


def _discovery_suggestions(s, shortlist):
    interests = db.jload(s.get("interests"), []) or []
    goals = db.jload(s.get("goals"), []) or []
    options = catalog.options_for(s.get("stream"), interests, goals)
    alternatives = [p for p in options if p["id"] not in shortlist]
    return [{
        "id": p["id"],
        "name": p["name"],
        "field": p["field"],
        "duration": p["duration"],
        "careers": p["careers"][:3],
        "match": p["match"],
    } for p in (alternatives or options)[:3]]


def compute(s):
    if (s.get("class_level") or 12) <= 10:
        return compute_class10(s)
    sid = s["id"]
    today = dt.date.today().isoformat()
    shortlist = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))
                 if r["path_id"] in catalog.DISCOVERY_PATH_BY_ID]
    saved_colleges = db.q1("""SELECT COUNT(*) n FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                              WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?))""",
                           (sid, *catalog.EXCLUDED_EXAMS))["n"]
    exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
             if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    mocks = db.q1("SELECT COUNT(*) n FROM mock_tests WHERE student_id=? AND exam_id NOT IN (?,?,?)",
                  (sid, *catalog.EXCLUDED_EXAMS))["n"]
    checklist = documents.checklist(s) if s["consent_status"] == "granted" else []
    docs_ok = sum(1 for d in checklist if d["uploaded"] and not d["issues"])
    apps = [r for r in db.q("SELECT exam_id, status FROM applications WHERE student_id=?", (sid,))
            if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    submitted = sum(1 for a in apps if a["status"] not in ("planned", "form_started"))
    appeared = sum(1 for a in apps if a["status"] in ("appeared", "result", "offer", "accepted", "joined"))
    choice = db.q1("SELECT COUNT(*) n FROM choice_lists WHERE student_id=? AND route IN ('CSAS','MHT-CET CAP','CLAT')",
                   (sid,))["n"]
    accepted = any(a["status"] in ("accepted", "joined") for a in apps)
    joined = any(a["status"] == "joined" for a in apps)
    profile_fields = [s.get(k) for k in ("stream", "class_level", "category", "domicile_state", "marks_10")]
    has_goals = bool(db.jload(s.get("goals"), []))
    has_interests = bool(db.jload(s.get("interests"), []))
    prefs = db.jload(s.get("prefs"), {}) or {}
    stage = prefs.get("stage")
    has_excluded_exam = bool(db.q1(
        "SELECT 1 FROM student_exams WHERE student_id=? AND exam_id IN (?,?,?) LIMIT 1",
        (sid, *catalog.EXCLUDED_EXAMS),
    ))
    if stage in {"studying", "mocks", "revising", "given", "counselling"} and not exams and has_excluded_exam:
        stage = "exploring_colleges"
    stage_answers = prefs.get("stage_answers") or {}
    stage_answer_keys = {
        "exploring_colleges": ("stage_college_search_progress", "stage_college_priority"),
        "colleges_selected": ("stage_college_shortlist_status",),
        "studying": ("stage_prep_progress", "stage_study_schedule", "stage_subjects"),
        "mocks": (),
        "exploring_other_courses": (),
        "revising": ("stage_revision_scope", "stage_revision_confidence"),
        "given": ("stage_exam_result", "stage_next_plan"),
        "counselling": ("stage_counselling_status", "stage_counselling_next"),
    }.get(stage, ())
    stage_progress = {
        "exploring_colleges": 0,
        "colleges_selected": 0,
        "studying": 0.25,
        "mocks": 0.5,
        "exploring_other_courses": 0,
        "revising": 0.75,
        "given": 1,
        "counselling": 1,
    }.get(stage, 0)
    prep_progress = {
        "starting": 0,
        "quarter": 0.25,
        "half": 0.5,
        "mostly": 0.75,
        "complete": 1,
    }.get(stage_answers.get("stage_prep_progress"))
    if stage == "studying" and prep_progress is not None:
        stage_progress = 0.25 + prep_progress * 0.5
    stage_answers_done = sum(1 for k in stage_answer_keys if stage_answers.get(k) is not None)
    calibration = min(1, stage_answers_done / len(stage_answer_keys)) if stage_answer_keys else 0
    prep_stages = {"studying", "mocks", "revising", "given", "counselling"}

    pct = {
        "discover": min(1, (sum(1 for f in profile_fields if f) / 5) * 0.5 + (0.25 if has_goals else 0) + (0.25 if has_interests else 0)),
        "choose": min(1, (min(len(shortlist), 3) / 3) * 0.5 + (min(len(exams), 3) / 3) * 0.5),
        "prepare": min(1, (0.6 * stage_progress) + (0.3 * (calibration if stage in prep_stages else 0)) + (0.1 * min(mocks, 5) / 5)),
        "documents": (docs_ok / len(checklist)) if checklist else 0,
        "apply": (submitted / len(apps)) if apps else 0,
        "exams": (appeared / len(apps)) if apps else 0,
        "counselling": 1 if accepted else (0.5 if choice else 0),
        "join": 1 if joined else (0.3 if accepted else 0),
    }
    stages = [{"id": k, "name": n, "desc": d, "progress": round(pct[k], 2)} for k, n, d in STAGES]
    current = next((st for st in stages if st["progress"] < 0.75), stages[-1])

    actions = []
    from .students import parent_features
    if s["consent_status"] != "granted" and parent_features():
        actions.append({"title": "Get your parent's consent", "why": "Needed by law before Kite can use your details", "tab": "me", "urgent": True})
    if not s.get("stream"):
        actions.append({"title": "Tell Kite your stream", "why": "Everything starts from your stream", "tab": "explore"})
    established_stage = stage in {"colleges_selected", "studying", "mocks", "revising", "given", "counselling"}
    if not has_interests and not established_stage:
        actions.append({"title": "Take the 1-minute discovery quiz", "why": "See every option after 12th that fits you", "tab": "explore"})
    if len(shortlist) < 2 and not established_stage:
        actions.append({"title": "Shortlist 2–3 paths you like", "why": "Compare courses, colleges and their entry routes", "tab": "explore"})
    if shortlist and not exams and stage != "mocks":
        actions.append({"title": "Compare the entry routes for your shortlist", "why": "Choose which official admissions processes to follow", "tab": "explore"})
    # dated actions from the calendar
    if exams:
        marks = ",".join("?" * len(exams))
        upcoming = db.q(f"""SELECT ev.*, e.name AS exam_name FROM exam_events ev JOIN exams e ON e.id=ev.exam_id
                            WHERE ev.exam_id IN ({marks}) AND COALESCE(ev.end_date, ev.date) >= ? ORDER BY COALESCE(ev.end_date, ev.date) LIMIT 4""",
                        (*exams, today))
        for ev in upcoming:
            key = ev["end_date"] or ev["date"]
            days = (dt.date.fromisoformat(key) - dt.date.today()).days
            verb = {"registration_close": "Registration closes", "exam": "Exam", "result": "Result", "admit_card": "Admit card",
                    "counselling": "Counselling", "correction": "Correction window closes"}.get(ev["kind"], ev["title"])
            actions.append({"title": f"{verb}: {ev['exam_name']} — in {days} days", "why": ev["title"] + ("" if ev["confirmed"] else " (expected date)"),
                            "tab": "apply" if ev["kind"] in ("registration_close", "correction") else "calendar", "date": key,
                            "urgent": days <= 14, "source": ev["source_url"]})
    if mocks == 0 and stage not in {"studying", "mocks", "revising", "given", "counselling"}:
        actions.append({"title": "Log your first mock test", "why": "Kite finds your weak areas", "tab": "prep"})
    missing_docs = [d["label"] for d in checklist if not d["uploaded"]]
    if checklist and missing_docs:
        actions.append({"title": f"Upload: {missing_docs[0]}", "why": f"{len(missing_docs)} documents still missing — some take weeks to get", "tab": "docs"})
    actions.sort(key=lambda a: (not a.get("urgent"), a.get("date") or "9999"))
    docs_needed = bool(checklist and docs_ok < len(checklist))
    stage_action = _stage_action(stage, has_interests, shortlist, exams, mocks, saved_colleges, apps, choice, docs_needed)
    return {"stages": stages, "current": current["id"], "next_actions": actions[:6],
            "shortlist": [catalog.DISCOVERY_PATH_BY_ID[p] for p in shortlist],
            "discovery_suggestions": _discovery_suggestions(s, shortlist),
            "my_exams": exams, "mocks": mocks, "saved_colleges": saved_colleges,
            "prep_stage": stage, "stage_calibration_done": stage_answers_done, "stage_calibration_total": len(stage_answer_keys),
            "stage_answers": {k: stage_answers[k] for k in stage_answer_keys if k in stage_answers},
            "stage_action": stage_action}


def _stage_action(stage, has_interests, shortlist, exams, mocks, saved_colleges, apps, choice, docs_needed=False):
    """Return one actionable dashboard task aligned with the stage the student selected."""
    app_by_exam = {a["exam_id"]: a["status"] for a in apps}
    if stage == "exploring_colleges":
        if not has_interests:
            return {"title": "Explore courses that fit you", "why": "Start with interests, then compare course and college options.", "href": "/explore"}
        if not shortlist:
            return {"title": "Shortlist courses you want to explore", "why": "Your choices help Kite compare relevant colleges and entry routes.", "href": "/explore"}
        return {"title": "Compare eligible colleges and cut-offs", "why": "Use official prior-year cut-offs as a guide, not a guarantee.", "href": "/explore/colleges"}
    if stage == "colleges_selected":
        if not saved_colleges:
            return {"title": "Review your college choices", "why": "Add or change colleges whenever you need to.", "href": "/explore/colleges"}
        return {"title": "Prepare documents and application forms", "why": "Check official requirements and upcoming deadlines.", "href": "/forms"}
    if stage == "studying":
        if not exams:
            return {"title": "Choose the exam you are preparing for", "why": "Kite will show its official dates and resources.", "href": "/dates/exams"}
        return {"title": "Review your exam syllabus and official resources", "why": "Start with the topics and resources for your tracked exams.", "href": "/prep"}
    if stage == "mocks":
        if not exams:
            return {"title": "Choose the exam you took a mock for", "why": "Enter its full-length score to compare with official cut-offs.", "href": "/home"}
        if not mocks:
            return {"title": "Enter your full-length mock score", "why": "Kite will compare it with sourced cut-offs, then guide you to documents and forms.", "href": "/home"}
        if docs_needed:
            return {"title": "Get your application documents ready", "why": "Your mock score is logged. Prepare required documents before filling exam forms.", "href": "/documents"}
        return {"title": "Continue with your exam application forms", "why": "Your mock score is logged. Review each tracked exam's form and deadline.", "href": "/forms"}
    if stage == "colleges_selected":
        if not saved_colleges:
            return {"title": "Add the colleges you have selected", "why": "Save your choices so Kite can show their exam forms and deadlines.", "href": "/explore/colleges"}
        if docs_needed:
            return {"title": "Get your application documents ready", "why": "Prepare the documents needed for your selected colleges' exams.", "href": "/documents"}
        return {"title": "Review and fill your application forms", "why": "Check forms and deadlines for the exams linked to your selected colleges.", "href": "/forms"}
    if stage == "exploring_other_courses":
        return {"title": "Explore other course options", "why": "Compare paths and entrance exams; you choose what to add.", "href": "/explore"}
    if stage == "revising":
        return {"title": "Continue revision from your exam syllabus", "why": "Use the official syllabus and resources for your tracked exams.", "href": "/prep"}
    if stage == "given":
        exam_id = next((e for e in exams if app_by_exam.get(e) not in ("result", "offer", "accepted", "joined")), exams[0] if exams else None)
        return {"title": "Update your exam result or rank" if exam_id else "Track the exam and result you are waiting for",
                "why": "Use your official scorecard or result notice.", "href": f"/exam/{exam_id}" if exam_id else "/dates/exams"}
    if stage == "counselling":
        return {"title": "Review counselling steps and your choices" if choice else "Prepare for counselling",
                "why": "Check official counselling notices and build your own choice list.", "href": "/counselling" if choice else "/explore/colleges"}
    if not has_interests:
        return {"title": "Start with the basics", "why": "Explore courses and discover what fits before choosing the next step.", "href": "/explore"}
    if not shortlist:
        return {"title": "Choose a course to explore", "why": "Shortlisting courses helps Kite tailor the next steps.", "href": "/explore"}
    return {"title": "Continue your admissions journey", "why": "Open the current dashboard step to see what is ready next.", "href": "/home"}
