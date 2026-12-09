"""The companion's spine: one journey from Class 11 to joining college, with progress
for each stage and the single most useful next step. Computed from the student's data,
so it updates itself as they use Kite."""
import datetime as dt

from . import catalog, db, documents, prep

STAGES = [
    ("discover", "Discover", "Find what fits you after Class 12"),
    ("choose", "Choose", "Shortlist courses, exams and colleges"),
    ("prepare", "Prepare", "Study plan and mock tests"),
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
        "boards": 1 if "boards" in done else (0.5 if prep.current_plan(s["id"]) else 0),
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
            "study_plan": False, "mocks": 0, "class10": True, "top_streams": [{"id": o["id"], "name": o["name"], "icon": o["icon"], "why": o["why"]} for o in top],
            "checklist": [{"id": k, "title": t, "why": w, "tab": tab,
                           "done": k in done or (k == "know" and pct["know"] >= 0.75) or (k == "stream" and pct["stream"] >= 0.6)}
                          for k, t, w, tab in after10.CHECKLIST]}


def compute(s):
    if (s.get("class_level") or 12) <= 10:
        return compute_class10(s)
    sid = s["id"]
    today = dt.date.today().isoformat()
    shortlist = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))]
    exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))]
    plan = prep.current_plan(sid)
    mocks = db.q1("SELECT COUNT(*) n FROM mock_tests WHERE student_id=?", (sid,))["n"]
    checklist = documents.checklist(s) if s["consent_status"] == "granted" else []
    docs_ok = sum(1 for d in checklist if d["uploaded"] and not d["issues"])
    apps = db.q("SELECT status FROM applications WHERE student_id=?", (sid,))
    submitted = sum(1 for a in apps if a["status"] not in ("planned", "form_started"))
    appeared = sum(1 for a in apps if a["status"] in ("appeared", "result", "offer", "accepted", "joined"))
    choice = db.q1("SELECT COUNT(*) n FROM choice_lists WHERE student_id=?", (sid,))["n"]
    accepted = any(a["status"] in ("accepted", "joined") for a in apps)
    joined = any(a["status"] == "joined" for a in apps)
    profile_fields = [s.get(k) for k in ("stream", "class_level", "category", "domicile_state", "marks_10")]
    has_goals = bool(db.jload(s.get("goals"), []))
    has_interests = bool(db.jload(s.get("interests"), []))

    pct = {
        "discover": min(1, (sum(1 for f in profile_fields if f) / 5) * 0.5 + (0.25 if has_goals else 0) + (0.25 if has_interests else 0)),
        "choose": min(1, (min(len(shortlist), 3) / 3) * 0.5 + (min(len(exams), 3) / 3) * 0.5),
        "prepare": min(1, (0.5 if plan else 0) + min(mocks, 5) / 10 + (plan["completion"] * 0.0 if plan else 0)),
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
    if not has_interests:
        actions.append({"title": "Take the 1-minute discovery quiz", "why": "See every option after 12th that fits you", "tab": "explore"})
    if len(shortlist) < 2:
        actions.append({"title": "Shortlist 2–3 paths you like", "why": "Kite turns them into exams, colleges and a plan", "tab": "explore"})
    if shortlist and not exams:
        actions.append({"title": "Track the entrance exams for your shortlist", "why": "So you never miss a registration date", "tab": "explore"})
    # calibre first: college suggestions stay hidden until Kite knows the student's level
    if s.get("stream") and (s.get("class_level") or 12) >= 12:
        from . import calibre
        if not calibre.summary(s)["has_signal"]:
            actions.append({"title": "Find your level: log a full mock or take the 10-minute test",
                            "why": "Kite suggests colleges only once it knows where you stand", "tab": "explore", "urgent": False})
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
    if exams and not plan:
        actions.append({"title": "Make your study plan", "why": "A week-by-week plan fitted to the days left", "tab": "prep"})
    if plan and mocks == 0:
        actions.append({"title": "Log your first mock test", "why": "Kite finds your weak areas", "tab": "prep"})
    missing_docs = [d["label"] for d in checklist if not d["uploaded"]]
    if checklist and missing_docs:
        actions.append({"title": f"Upload: {missing_docs[0]}", "why": f"{len(missing_docs)} documents still missing — some take weeks to get", "tab": "apply"})
    actions.sort(key=lambda a: (not a.get("urgent"), a.get("date") or "9999"))
    return {"stages": stages, "current": current["id"], "next_actions": actions[:6],
            "shortlist": [catalog.PATH_BY_ID[p] for p in shortlist if p in catalog.PATH_BY_ID],
            "my_exams": exams, "study_plan": bool(plan), "mocks": mocks}
