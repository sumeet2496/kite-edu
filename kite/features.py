"""Student tools: marks-to-rank predictor, study timer and streaks, and side-by-side college comparison."""
import datetime as dt

from . import calibre, db

PREDICT_EXAMS = ["jee-main", "jee-advanced", "neet-ug", "mht-cet", "clat"]
BRANCHES = {  # onboarding choice -> words that identify the course name
    "Computer Science": ["computer", "cse", "software", "information technology"],
    "AI and Data Science": ["artificial intelligence", "data science", "machine learning", "ai "],
    "Electronics": ["electronics", "communication", "ece", "vlsi"],
    "Electrical": ["electrical"],
    "Mechanical": ["mechanical", "production", "industrial", "automobile"],
    "Civil": ["civil", "construction"],
    "Chemical": ["chemical", "biotechnology", "bio"],
    "Aerospace": ["aerospace", "aeronautical"],
    "Metallurgy and Mining": ["metallurg", "mining", "materials"],
    "Architecture": ["architecture", "b.arch", "planning"],
}


def branch_match(course_name, branches):
    n = (course_name or "").lower()
    return any(w in n for b in branches or [] for w in BRANCHES.get(b, []))


def _latest_cutoffs(exam_id, category, home_state=None, goal=None):
    """Most lenient latest-round closing value per course for a category (all-India / other-state quotas,
    plus home-state quota where the student's state matches the college's state)."""
    rows = db.q("""SELECT cu.course_id, cu.quota, cu.closing_rank, cu.year, cu.round, cu.source_url,
                          c.name AS course, c.metric, co.name AS college, co.city, co.state, co.nirf_rank, co.type
                   FROM cutoffs cu JOIN courses c ON c.id=cu.course_id JOIN colleges co ON co.id=c.college_id
                   WHERE c.exam_id=? AND cu.category=? AND (? IS NULL OR c.goal=?) AND COALESCE(cu.gender_pool,'Gender-Neutral')!='Female-only'
                     AND cu.year=(SELECT MAX(year) FROM cutoffs WHERE course_id=cu.course_id)
                     AND cu.round=(SELECT MAX(round) FROM cutoffs WHERE course_id=cu.course_id AND year=cu.year)""", (exam_id, category, goal, goal))
    best = {}
    for r in rows:
        if r["quota"] == "HS" and not (home_state and r["state"] == home_state):
            continue
        cur = best.get(r["course_id"])
        lenient = (lambda a, b: a > b) if r["metric"] == "rank" else (lambda a, b: a < b)
        if not cur or lenient(r["closing_rank"], cur["closing_rank"]):
            best[r["course_id"]] = r
    return list(best.values())


def predict(exam_id, marks, category="GEN", home_state=None, goal=None):
    """Marks -> estimated percentile/rank, plus how many colleges with official cut-offs that would have reached last year."""
    if exam_id not in PREDICT_EXAMS:
        raise ValueError("Predictor supports: " + ", ".join(PREDICT_EXAMS))
    m = calibre.MODELS[exam_id]
    marks = max(0.0, min(float(marks), m["max"]))
    est = calibre.from_marks(exam_id, marks, category)
    lo = calibre.from_marks(exam_id, max(0, marks - m["max"] * 0.03), category)
    hi = calibre.from_marks(exam_id, min(m["max"], marks + m["max"] * 0.03), category)
    if exam_id == "mht-cet":
        home_state = home_state or "Maharashtra"
        goal = goal if goal in ("engineering", "pharmacy") else "engineering"
    cat = category if category in ("GEN", "EWS", "OBC-NCL", "SC", "ST") else "GEN"
    cuts = _latest_cutoffs(exam_id, cat, home_state, goal)
    vs_general = False
    if not cuts and cat != "GEN":
        cuts, vs_general = _latest_cutoffs(exam_id, "GEN", home_state, goal), True
    rank = est.get("rank") if vs_general else (est.get("category_rank") or est.get("rank"))

    def fits(c):  # compare like with like: ranks with ranks, percentiles with percentiles
        if c["metric"] == "percentile":
            return est.get("percentile") is not None and c["closing_rank"] <= est["percentile"]
        return rank is not None and c["closing_rank"] >= rank
    reached = [c for c in cuts if fits(c)]
    val_key = "percentile" if cuts and cuts[0]["metric"] == "percentile" else "rank"
    you = est.get("percentile") if val_key == "percentile" else rank
    reached.sort(key=lambda c: (c["nirf_rank"] or 999, c["closing_rank"] if c["metric"] == "rank" else -c["closing_rank"]))
    seen, top = set(), []
    for c in reached:
        if c["college"] not in seen:
            seen.add(c["college"])
            top.append({"college": c["college"], "course": c["course"], "city": c["city"], "closing": c["closing_rank"],
                        "year": c["year"], "round": c["round"], "quota": c["quota"], "source": c["source_url"], "metric": c["metric"]})
    return {"exam_id": exam_id, "label": m["label"], "max": m["max"], "marks": marks, "estimate": est,
            "range": {"low": lo, "high": hi}, "compared_on": val_key, "your_value": you,
            "courses_reached": len(reached), "colleges_reached": len(seen), "courses_with_data": len(cuts),
            "top_colleges": top[:8], "home_state": home_state, "goal": goal,
            "note": "An estimate from past years' marks-vs-rank patterns and last year's official closing ranks. "
                    "Real ranks shift every year with paper difficulty; never a guarantee."}


# ---------------- study timer ----------------

def log_study(student_id, minutes, subject=None):
    minutes = max(1, min(int(minutes), 600))
    db.ex("INSERT INTO study_sessions(student_id, day, minutes, subject) VALUES (?,?,?,?)",
          (student_id, dt.date.today().isoformat(), minutes, (subject or "").strip()[:40] or None))


def study_summary(student):
    sid = student["id"]
    today = dt.date.today()
    goal = int(60 * float((db.jload(student.get("prefs"), {}) or {}).get("study_hours") or 3))
    rows = db.q("SELECT day, SUM(minutes) m FROM study_sessions WHERE student_id=? AND day>=? GROUP BY day",
                (sid, (today - dt.timedelta(days=60)).isoformat()))
    by_day = {r["day"]: r["m"] for r in rows}
    streak, d = 0, today
    if not by_day.get(d.isoformat()):
        d -= dt.timedelta(days=1)  # today not studied yet: the streak is still alive until midnight
    while by_day.get(d.isoformat(), 0) >= 20:
        streak += 1
        d -= dt.timedelta(days=1)
    last14 = [{"day": (today - dt.timedelta(days=i)).isoformat(), "minutes": by_day.get((today - dt.timedelta(days=i)).isoformat(), 0)}
              for i in range(13, -1, -1)]
    week = db.q("""SELECT COALESCE(subject,'General') subject, SUM(minutes) m FROM study_sessions
                   WHERE student_id=? AND day>=? GROUP BY 1 ORDER BY m DESC""", (sid, (today - dt.timedelta(days=6)).isoformat()))
    week_total = sum(w["m"] for w in week)
    best = max([0] + [v for v in by_day.values()])
    return {"today": by_day.get(today.isoformat(), 0), "goal": goal, "streak": streak, "last14": last14,
            "week_total": week_total, "week_avg_hours": round(week_total / 7 / 60, 1), "by_subject": week, "best_day": best}


# ---------------- compare ----------------

def compare(course_ids, student=None):
    from . import rules
    cat = (student or {}).get("category") or "GEN"
    live = {m["course_id"]: m for m in rules.college_matches(student, limit=5000, include_unrated=True)} if student else {}
    out = []
    for cid in course_ids[:4]:
        r = db.q1("""SELECT c.id, c.name course, c.route, c.exam_id, c.metric, c.fee_lakh_per_year, c.seats,
                            co.name college, co.city, co.state, co.type, co.nirf_rank, co.website
                     FROM courses c JOIN colleges co ON co.id=c.college_id WHERE c.id=?""", (cid,))
        if not r:
            continue
        hist = db.q("""SELECT year, MAX(round) rnd FROM cutoffs WHERE course_id=? GROUP BY year ORDER BY year DESC LIMIT 2""", (cid,))
        trend = []
        for h in hist:
            q = db.q("""SELECT quota, closing_rank, source_url FROM cutoffs WHERE course_id=? AND year=? AND round=? AND category=?
                        AND COALESCE(gender_pool,'Gender-Neutral')!='Female-only'""", (cid, h["year"], h["rnd"], cat))
            home = (student or {}).get("domicile_state")
            q = [x for x in q if x["quota"] != "HS" or (home and home == r["state"])] or ([] if home else q)
            if q:
                pick = max(q, key=lambda x: x["closing_rank"]) if r["metric"] == "rank" else min(q, key=lambda x: x["closing_rank"])
                trend.append({"year": h["year"], "round": h["rnd"], "closing": pick["closing_rank"], "quota": pick["quota"], "source": pick["source_url"]})
        exam = db.q1("SELECT name FROM exams WHERE id=?", (r["exam_id"],))
        m = live.get(cid, {})
        out.append({**r, "exam": exam["name"] if exam else r["exam_id"], "category": cat, "cutoffs": trend,
                    "chance": m.get("chance"), "your_value": m.get("your_value")})
    return out


# ---------------- exam hub: one page per exam ----------------

STATUS_ORDER = ["planned", "form_started", "submitted", "admit_card", "appeared", "result", "offer", "accepted", "joined"]
HUB_STEPS = [  # step id, label, application status that completes it, event kinds that date it
    ("form", "Fill the form", "form_started", ("registration_window", "registration_open", "registration_close")),
    ("submit", "Pay the fee and submit", "submitted", ("registration_close", "registration_window", "correction")),
    ("admit", "Download the admit card", "admit_card", ("admit_card",)),
    ("exam", "Write the exam", "appeared", ("exam",)),
    ("result", "Check the result", "result", ("result",)),
    ("counselling", "Counselling and seat", "offer", ("counselling",)),
]


def exam_hub(student, exam_id):
    from . import autofill, prep, rules
    e = db.q1("SELECT * FROM exams WHERE id=?", (exam_id,))
    if not e:
        return None
    sid = student["id"]
    today = dt.date.today().isoformat()
    tracked = bool(db.q1("SELECT 1 FROM student_exams WHERE student_id=? AND exam_id=?", (sid, exam_id)))
    elig = (rules.check_eligibility(student, [exam_id])["results"] or [None])[0]
    events = db.q("SELECT kind, title, date, end_date, confirmed, source_url FROM exam_events WHERE exam_id=? ORDER BY date", (exam_id,))
    for ev in events:
        end = ev["end_date"] or ev["date"]
        ev["state"] = "past" if end < today else ("now" if ev["date"] <= today <= end else "upcoming")
        ev["days"] = (dt.date.fromisoformat(end if ev["state"] == "now" else ev["date"]) - dt.date.today()).days
    nxt = next((ev for ev in events if ev["state"] != "past"), None)
    app = db.q1("SELECT * FROM applications WHERE student_id=? AND exam_id=?", (sid, exam_id))
    status = (app or {}).get("status") or ("planned" if tracked else None)
    rank = STATUS_ORDER.index(status) if status in STATUS_ORDER else -1
    steps = []
    for sid_, label, done_status, kinds in HUB_STEPS:
        ev = next((x for x in events if x["kind"] in kinds and x["state"] != "past"), None) or \
             next((x for x in reversed(events) if x["kind"] in kinds), None)
        done = rank >= STATUS_ORDER.index(done_status)
        steps.append({"id": sid_, "label": label, "done": done, "event": ev})
    current = next((st["id"] for st in steps if not st["done"]), None)
    docs = {d["doc_type"]: d for d in db.q("""SELECT id, doc_type, filename, created_at FROM documents WHERE student_id=? AND doc_type IN (?,?,?)
                                              ORDER BY id""", (sid, f"confirmation_{exam_id}", f"admit_{exam_id}", f"scorecard_{exam_id}"))}
    admit_ev = next((x for x in events if x["kind"] == "admit_card"), None)
    plan = prep.current_plan(sid, exam_id)
    mocks = prep.mock_summary(sid, exam_id)
    prediction = None
    if exam_id in PREDICT_EXAMS and mocks.get("latest_percent") is not None:
        mx = calibre.MODELS[exam_id]["max"]
        try:
            p = predict(exam_id, mocks["latest_percent"] * mx / 100, student.get("category") or "GEN", student.get("domicile_state"))
            prediction = {"estimate": p["estimate"], "colleges_reached": p["colleges_reached"], "marks": p["marks"], "max": mx}
        except Exception:
            prediction = None
    routes = [r["route"] for r in db.q("SELECT DISTINCT route FROM courses WHERE exam_id=? AND route IS NOT NULL", (exam_id,))]
    colleges = db.q1("SELECT COUNT(DISTINCT college_id) n FROM courses WHERE exam_id=?", (exam_id,))["n"]
    notices = db.q("SELECT title, url, published_on FROM notices WHERE exam_id=? ORDER BY id DESC LIMIT 3", (exam_id,))
    return {
        "exam": {k: e[k] for k in ("id", "name", "body", "category", "official_url", "fee", "eligibility_summary")},
        "documents_asked": db.jload(e["documents"], []), "tracked": tracked, "eligibility": elig,
        "events": events, "next": nxt, "status": status, "application": app, "steps": steps, "current_step": current,
        "form": autofill.readiness(student, exam_id) if tracked else None,
        "admit_card": {"event": admit_ev, "uploaded": docs.get(f"admit_{exam_id}"), "download_from": e["official_url"]},
        "confirmation": docs.get(f"confirmation_{exam_id}"), "scorecard": docs.get(f"scorecard_{exam_id}"),
        "prep": {"plan": bool(plan), "completion": (plan or {}).get("completion"), "mocks": len(mocks["tests"]),
                 "latest_percent": mocks.get("latest_percent"), "trend": mocks.get("trend")},
        "prediction": prediction, "routes": routes, "colleges": colleges, "notices": notices,
    }


# ---------------- Ask Kite: suggestions from the student's own situation ----------------

def chat_suggestions(student):
    from . import documents
    sid = student["id"]
    cl = student.get("class_level") or 12
    goals = db.jload(student.get("goals"), []) or []
    exams = db.q("SELECT e.id, e.name FROM student_exams se JOIN exams e ON e.id=se.exam_id WHERE se.student_id=? ORDER BY se.rowid", (sid,))
    today = dt.date.today().isoformat()
    nxt = db.q1("""SELECT ev.title, e.name FROM exam_events ev JOIN exams e ON e.id=ev.exam_id JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                   WHERE COALESCE(ev.end_date, ev.date) >= ? ORDER BY COALESCE(ev.end_date, ev.date) LIMIT 1""", (sid, today))
    groups = []
    if cl <= 10:
        groups.append({"icon": "🧭", "title": "Choosing a stream", "prompts": [
            "Which stream suits me after Class 10?", "Science or Commerce: what's the difference?", "What is a polytechnic diploma?",
            "Can I do engineering after a diploma?"]})
        groups.append({"icon": "📚", "title": "Class 10 and next year", "prompts": ["How should I plan for my board exams?", "What is the NSEJS olympiad?",
                                                                              "How does Class 11 admission work in my state?"]})
    else:
        first = [f"When is the next {nxt['name']} date?"] if nxt else []
        groups.append({"icon": "🗓️", "title": "This week", "prompts": first + ["Plan my week", "What should I do next?", "How ready am I?"]})
        ex = [f"How do I fill the {e['name']} form?" for e in exams[:2]] + [f"Am I eligible for {e['name']}?" for e in exams[:1]]
        groups.append({"icon": "📝", "title": "Exams and forms", "prompts": ex or ["Which exams am I eligible for?", "Which entrance exams should I take?"]})
        col = ["Colleges for me", "Explain freeze, float and slide"]
        if "engineering" in goals:
            col.insert(1, "Which NITs can I get with my rank?")
        if "medicine" in goals:
            col.insert(1, "Which government medical colleges can I get?")
        groups.append({"icon": "🏛️", "title": "Colleges and counselling", "prompts": col})
        groups.append({"icon": "📚", "title": "Preparation", "prompts": ["Make my study plan", f"I scored 150/300 in my {exams[0]['name'] if exams else 'JEE Main'} mock",
                                                                       "How do I improve my weak subjects?"]})
    if student.get("consent_status") == "granted":
        missing = [i for i in documents.vault(student)["items"] if i["mandatory"] and i["status"] == "missing"][:2]
        if missing:
            groups.append({"icon": "📂", "title": "Documents", "prompts": [f"How do I get my {m['label'].lower()}?" for m in missing] + ["Check my documents"]})
    groups.append({"icon": "🎤", "title": "Coach", "prompts": ["Start a mock interview", "Give feedback on my essay", "Scholarships for me"]})
    return {"groups": groups}
