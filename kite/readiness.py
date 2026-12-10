"""Two scores that tell a student where they stand, recomputed from their own data every time:

- prep level (0-100): how ready they are for their main exam (mock scores, syllabus covered,
  how regularly they test, and whether Kite knows their level)
- readiness (0-100): how far along the whole journey is (profile, exams, plan, documents, forms)

Each part comes with the one thing that would raise it most. The daily value is kept in
score_history so students see their trend."""
import datetime as dt

from . import db, documents, prep

BANDS = [(80, "Exam-ready"), (60, "On track"), (35, "Building up"), (0, "Getting started")]


def band(score):
    return next(label for cut, label in BANDS if score >= cut)


def activity(sid, text, tab=None, kind="update", actor="student"):
    """Record something that changed in the student's journey (shown as 'Recent updates')."""
    db.ex("INSERT INTO activity(student_id, kind, text, tab, actor) VALUES (?,?,?,?,?)", (sid, kind, text, tab, actor))


def recent_activity(sid, limit=12):
    return db.q("SELECT kind, text, tab, actor, created_at FROM activity WHERE student_id=? ORDER BY id DESC LIMIT ?", (sid, limit))


def _main_exam(sid):
    plan = prep.current_plan(sid)
    if plan and plan.get("exam_id") != "combined":
        return plan.get("exam_id")
    r = db.q1("SELECT exam_id FROM mock_tests WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,))
    if r:
        return r["exam_id"]
    r = db.q1("SELECT exam_id FROM student_exams WHERE student_id=? ORDER BY rowid LIMIT 1", (sid,))
    return r["exam_id"] if r else None


def prep_level(s):
    sid = s["id"]
    exam = _main_exam(sid)
    plan = (prep.current_plan(sid, exam) if exam else None) or prep.current_plan(sid)
    mocks = prep.mock_summary(sid, exam) if exam else {"tests": []}
    diag = db.q1("SELECT score, max_score FROM diagnostics WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,))
    month_ago = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    recent = sum(1 for t in mocks["tests"] if (t.get("taken_on") or "") >= month_ago)
    parts = []
    # 1. test performance (45): latest mock, else the 10-minute diagnostic at half weight
    if mocks.get("latest_percent") is not None:
        perf = mocks["latest_percent"]
        if mocks.get("trend") == "improving":
            perf = min(100, perf + 5)
        parts.append(("Test scores", round(45 * perf / 100), 45,
                      f"Latest mock {mocks['latest_percent']}%" + (f", {mocks['trend']}" if mocks.get("trend") else ""),
                      "Work on " + ", ".join(mocks["weak_subjects"]) if mocks.get("weak_subjects") else "Log subject-wise scores to find weak areas", "prep"))
    elif diag and diag["max_score"]:
        pct = 100 * diag["score"] / diag["max_score"]
        parts.append(("Test scores", round(22 * pct / 100), 45, f"10-minute test: {round(pct)}%", "Log a full-length mock for a real reading", "prep"))
    else:
        parts.append(("Test scores", 0, 45, "No mock logged yet", "Take a full mock (or Kite's 10-minute test) and log it", "prep"))
    # 2. syllabus covered (30)
    comp = plan["completion"] if plan else 0
    parts.append(("Syllabus covered", round(30 * comp), 30, f"{round(comp * 100)}% of your plan's topics done" if plan else "No study plan yet",
                  "Tick off topics in your study plan as you finish them" if plan else "Make a study plan fitted to the days left", "prep"))
    # 3. regular practice (15): mocks in the last 30 days (4 = full marks)
    parts.append(("Regular practice", round(15 * min(recent, 4) / 4), 15, f"{recent} mock(s) in the last 30 days",
                  "Aim for one full mock a week" if recent < 4 else "Keep the weekly mock habit", "prep"))
    # 4. study time committed (10)
    week = db.q1("SELECT SUM(minutes) m FROM study_sessions WHERE student_id=? AND day>=?",
                 (sid, (dt.date.today() - dt.timedelta(days=6)).isoformat()))["m"]
    if week:  # real logged time beats the planned number
        hours = round(week / 7 / 60, 1)
        parts.append(("Study time", round(10 * min(hours, 5) / 5), 10, f"{hours} h a day logged this week",
                      "Use the study timer every session; 4-5 focused hours a day is a strong pace", "prep"))
    else:
        hours = (db.jload(s.get("prefs"), {}) or {}).get("study_hours") or (plan or {}).get("hours_per_day") or 0
        parts.append(("Study time", round(5 * min(float(hours), 5) / 5), 10, f"{hours} hours a day planned (not logged yet)" if hours else "Not set",
                      "Start the study timer when you study; logged hours count double", "prep"))
    score = sum(p[1] for p in parts)
    return {"score": score, "band": band(score), "exam_id": exam, "parts": _fmt(parts), "tip": _best_tip(parts)}


def journey_readiness(s):
    sid = s["id"]
    goals = db.jload(s.get("goals"), []) or []
    exams = db.q1("SELECT COUNT(*) n FROM student_exams WHERE student_id=?", (sid,))["n"]
    saved = db.q1("SELECT COUNT(*) n FROM saved_colleges WHERE student_id=?", (sid,))["n"]
    paths = db.q1("SELECT COUNT(*) n FROM shortlist WHERE student_id=?", (sid,))["n"]
    vs = documents.vault(s)["summary"] if s.get("consent_status") == "granted" else {"mandatory_total": 0, "mandatory_ready": 0}
    apps = db.q("SELECT status FROM applications WHERE student_id=?", (sid,))
    moving = sum(1 for a in apps if a["status"] not in ("planned",))
    filled = sum(1 for k in ("stream", "category", "domicile_state", "marks_10", "dob") if s.get(k))
    parts = [
        ("Profile", round(15 * (filled / 5 * 0.7 + (0.3 if goals else 0))), 15, f"{filled}/5 key details" + (", goals set" if goals else ""),
         "Add your category, domicile and marks: eligibility depends on them", "me"),
        ("Options chosen", round(15 * min(paths, 2) / 2), 15, f"{paths} path(s) shortlisted", "Shortlist 2 courses you'd be happy with", "explore"),
        ("Exams tracked", round(15 * min(exams, 3) / 3), 15, f"{exams} exam(s) with reminders", "Track the exams for your shortlist", "explore"),
        ("College list", round(15 * min(saved, 6) / 6), 15, f"{saved} college(s) saved", "Save 6 or more colleges: a mix of dream, target and safe", "colleges"),
        ("Documents", round(20 * vs["mandatory_ready"] / vs["mandatory_total"]) if vs["mandatory_total"] else 0, 20,
         f"{vs['mandatory_ready']}/{vs['mandatory_total']} mandatory ready", "Upload your mandatory documents; some take weeks to get", "docs"),
        ("Forms", round(20 * (moving / len(apps))) if apps else 0, 20, f"{moving}/{len(apps)} under way" if apps else "None yet",
         "Start the next application form before its deadline", "apply"),
    ]
    score = sum(p[1] for p in parts)
    return {"score": score, "band": band(score), "parts": _fmt(parts), "tip": _best_tip(parts)}


def class10_readiness(s):
    prefs = db.jload(s.get("prefs"), {}) or {}
    done = set(prefs.get("class10_done") or [])
    picks = prefs.get("stream_picks") or []
    parts = [
        ("Know yourself", 25 if db.jload(s.get("interests"), []) else 0, 25, "Interest quiz done" if db.jload(s.get("interests"), []) else "Quiz not taken",
         "Take the 1-minute interest quiz", "explore"),
        ("Stream shortlist", 25 if picks or s.get("stream") else 0, 25, f"{len(picks)} option(s) shortlisted", "Shortlist 1-2 options after 10th", "explore"),
        ("Board exam plan", 25 if "boards" in done else 0, 25, "Planned" if "boards" in done else "Not yet", "Make a revision plan for your board exams", "home"),
        ("Class 11 admission", 25 if "admission" in done else 0, 25, "Ready" if "admission" in done else "Not yet",
         "Find your school's or state's Class 11 admission process", "home"),
    ]
    score = sum(p[1] for p in parts)
    return {"score": score, "band": band(score), "parts": _fmt(parts), "tip": _best_tip(parts)}


def _fmt(parts):
    return [{"name": n, "points": got, "max": mx, "status": st, "tip": tip, "tab": tab} for n, got, mx, st, tip, tab in parts]


def _best_tip(parts):
    n, got, mx, st, tip, tab = max(parts, key=lambda p: p[2] - p[1])
    return {"text": tip, "tab": tab, "gain": mx - got}


def scores(s):
    """Both scores, saved once a day for the trend line."""
    ten = (s.get("class_level") or 12) <= 10
    pl = None if ten else prep_level(s)
    jr = class10_readiness(s) if ten else journey_readiness(s)
    today = dt.date.today().isoformat()
    db.ex("""INSERT INTO score_history(student_id, day, prep, readiness) VALUES (?,?,?,?)
             ON CONFLICT(student_id, day) DO UPDATE SET prep=excluded.prep, readiness=excluded.readiness""",
          (s["id"], today, pl["score"] if pl else None, jr["score"]))
    hist = db.q("SELECT day, prep, readiness FROM score_history WHERE student_id=? ORDER BY day DESC LIMIT 30", (s["id"],))[::-1]
    return {"prep": pl, "readiness": jr, "history": hist, "class10": ten}
