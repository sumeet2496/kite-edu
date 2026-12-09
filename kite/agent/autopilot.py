"""Kite Autopilot: an agent that manages the student's journey.

Each run is one observe → plan → act → report loop:

  observe   read the student's state (profile, goals, exams, plan, mocks, saved colleges, documents, dates)
  plan      list every useful step, each marked AUTO (safe, reversible, inside Kite) or ASK (needs the student)
  act       carry out the AUTO steps through the same tools the chat agent uses, and log each one
  report    a short brief for the week: what Kite did, what the student should do, what's coming up

AUTO steps only ever change the student's own Kite data, and each can be undone from the app
(untrack an exam, remove a saved college, delete a plan). Kite never fills or submits a portal
form, pays, picks counselling choices or contacts anyone for the student: those are always ASK.
Runs on demand ("Run Autopilot"), right after sign-up, from chat, and daily for students who
switched it on."""
import datetime as dt

from .. import calibre, catalog, db, prep, readiness, rules, tools

MAX_AUTO_EXAMS = 3


def _state(s):
    sid = s["id"]
    prefs = db.jload(s.get("prefs"), {}) or {}
    return {
        "sid": sid, "prefs": prefs, "goals": db.jload(s.get("goals"), []) or [],
        "class10": (s.get("class_level") or 12) <= 10,
        "consent": s.get("consent_status") == "granted",
        "exams": [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))],
        "paths": [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))],
        "saved": db.q1("SELECT COUNT(*) n FROM saved_colleges WHERE student_id=?", (sid,))["n"],
        "plan": prep.current_plan(sid),
        "last_mock": (db.q1("SELECT MAX(taken_on) d FROM mock_tests WHERE student_id=?", (sid,)) or {}).get("d"),
        "has_level": False if (s.get("class_level") or 12) <= 10 else calibre.summary(s)["has_signal"],
    }


def _exam_candidates(s, st):
    """Exams worth tracking: eligible ones for the student's shortlisted paths first, then for their goals."""
    elig = {r["exam_id"]: r for r in rules.check_eligibility(s)["results"]}
    from_paths = [e for p in st["paths"] if p in catalog.PATH_BY_ID for e in catalog.PATH_BY_ID[p]["exams"]]
    from_goals = [e for g in st["goals"] for e in rules.GOAL_EXAMS.get(g, [])]
    out = []
    for e in from_paths + from_goals:
        if e in out or e in st["exams"] or e not in elig or elig[e]["status"] == "not_eligible":
            continue
        out.append(e)
    return out


def plan_steps(s, st):
    """Every useful step right now, in priority order. kind = auto | ask."""
    steps = []
    name = lambda e: (db.q1("SELECT name FROM exams WHERE id=?", (e,)) or {}).get("name", e)  # noqa: E731
    if st["class10"]:
        from .. import after10
        if not db.jload(s.get("interests"), []):
            steps.append(("ask", "Take the 1-minute interest quiz", "Kite needs it to suggest a stream", "explore", None))
        if not st["prefs"].get("stream_picks"):
            top = after10.recommend(s)[:2]
            steps.append(("ask", "Shortlist your options after 10th", "Start with " + " and ".join(o["name"] for o in top), "explore", None))
        if st["consent"] and not st["exams"]:
            pick = "nsejs" if (s.get("marks_10") or 0) >= 75 and st["prefs"].get("background", {}).get("maths_feel") != "hard" else None
            if pick:
                steps.append(("auto", f"Track {name(pick)}", "An optional head start that fits a strong science student", "calendar",
                              lambda: tools.run("add_exam", st["sid"], {"exam_id": pick})))
        return steps

    if not s.get("stream"):
        steps.append(("ask", "Tell Kite your stream", "Everything else depends on it", "me", None))
        return steps
    if not st["goals"] and not st["paths"]:
        steps.append(("ask", "Shortlist 2 courses you like", "Kite turns them into exams, colleges and a plan", "explore", None))
    # exams
    if st["consent"]:
        room = max(0, MAX_AUTO_EXAMS - len(st["exams"]))
        for e in _exam_candidates(s, st)[:room]:
            steps.append(("auto", f"Track {name(e)}", "You're eligible and it fits your goals; dates and reminders are now on", "calendar",
                          (lambda e=e: tools.run("add_exam", st["sid"], {"exam_id": e}))))
    # study plan for the main exam
    plan_exam = next((e for e in st["exams"] + _exam_candidates(s, st) if e in prep.SYLLABUS), None)
    if not st["plan"] and plan_exam:
        hours = float(st["prefs"].get("study_hours") or 4)
        steps.append(("auto", f"Make a study plan for {name(plan_exam)}", f"Week by week to the exam, {hours:g} hours a day", "prep",
                      lambda: prep.build_plan(st["sid"], plan_exam, hours_per_day=hours)))
    # level and mocks
    if not st["has_level"]:
        steps.append(("ask", "Find your level: log a full mock or take the 10-minute test", "Kite matches colleges only once it knows where you stand", "explore", None))
    elif st["saved"] == 0:
        steps.append(("auto", "Build your college list", "A balanced mix of dream, target and safe colleges at your level", "colleges",
                      lambda: _build_college_list(s)))
    if st["plan"] and (not st["last_mock"] or st["last_mock"] < (dt.date.today() - dt.timedelta(days=14)).isoformat()):
        steps.append(("ask", "Take a full mock this week", "No mock in the last two weeks; regular mocks are the best predictor of results", "prep", None))
    # documents and forms: always the student's job (Kite never submits)
    if st["consent"]:
        from .. import documents
        missing = [d["label"] for d in documents.checklist(s) if not d["uploaded"]]
        if missing:
            steps.append(("ask", f"Upload {missing[0]}", f"{len(missing)} document(s) still missing; some take weeks to get", "apply", None))
    return steps


def _build_college_list(s):
    """Up to 2 dream (reach), 3 target and 2 safe colleges from Kite's matches. One course per college: the most
    sought-after one in that band (lowest closing rank / highest percentile), so the list isn't all low-demand branches.
    Colleges matching the student's stated location / type preferences and budget come first, then by NIRF rank."""
    m = [r for r in rules.college_matches(s, limit=5000) if r["chance"] in ("reach", "target", "safe") and r["closing_last_round"] is not None]
    from ..features import branch_match
    branches = (db.jload(s.get("prefs"), {}) or {}).get("branches") or []
    if branches and any(branch_match(r["course"], branches) for r in m):
        m = [r for r in m if branch_match(r["course"], branches)]  # only the branches the student asked for
    demand = lambda r: r["closing_last_round"] if r["metric"] == "rank" else -r["closing_last_round"]  # noqa: E731
    best = {}
    for r in m:  # best (most in-demand) course per college and band
        k = (r["college"], r["chance"])
        if k not in best or demand(r) < demand(best[k]):
            best[k] = r
    quota = {"reach": 2, "target": 3, "safe": 2}
    picks = {b: [] for b in quota}
    seen = set()
    for r in sorted(best.values(), key=lambda x: (not x["preferred"], x["over_budget"], x["nirf_rank"] or 999)):
        b = r["chance"]
        if len(picks[b]) < quota[b] and r["college"] not in seen:
            picks[b].append(r)
            seen.add(r["college"])
    for b, rows in picks.items():
        for r in rows:
            db.ex("INSERT OR IGNORE INTO saved_colleges(student_id, course_id, bucket, added_by, note) VALUES (?,?,?,?,?)",
                  (s["id"], r["course_id"], {"reach": "dream"}.get(b, b), "kite", f"Added by Autopilot ({b} at your level)"))
    return {"saved": sum(len(v) for v in picks.values())}


def run(student_id, act=True):
    """One agent loop. act=False only plans (a preview)."""
    s = tools.get_student(student_id)
    st = _state(s)
    steps = plan_steps(s, st)
    done, todo = [], []
    for kind, title, why, tab, fn in steps:
        if kind == "auto" and act and fn:
            try:
                fn()
                done.append({"title": title, "why": why, "tab": tab})
                readiness.activity(student_id, f"{title}: {why}", tab, "autopilot", actor="kite")
            except Exception as e:  # one failed step never stops the rest
                todo.append({"title": title, "why": f"Kite couldn't do this automatically ({e}); you can do it yourself", "tab": tab})
        else:
            todo.append({"title": title, "why": why, "tab": tab, "auto": kind == "auto"})
    s = tools.get_student(student_id)
    sc = readiness.scores(s)
    upcoming = _upcoming(student_id)
    brief = _brief(s, done, todo, upcoming, sc)
    if act:
        db.ex("UPDATE students SET prefs=json_set(COALESCE(prefs,'{}'), '$.autopilot_last_run', ?) WHERE id=?",
              (dt.datetime.now().isoformat(timespec="minutes"), student_id))
    return {"done": done, "todo": todo, "upcoming": upcoming, "scores": sc, "brief": brief,
            "enabled": bool((db.jload(s.get("prefs"), {}) or {}).get("autopilot"))}


def _upcoming(sid, days=45):
    today = dt.date.today()
    rows = db.q("""SELECT ev.title, ev.kind, COALESCE(ev.end_date, ev.date) d, ev.confirmed, ev.source_url, e.name exam
                   FROM exam_events ev JOIN exams e ON e.id=ev.exam_id JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                   WHERE COALESCE(ev.end_date, ev.date) BETWEEN ? AND ? ORDER BY d LIMIT 6""",
                (sid, today.isoformat(), (today + dt.timedelta(days=days)).isoformat()))
    return [{**r, "in_days": (dt.date.fromisoformat(r["d"]) - today).days} for r in rows]


def _brief(s, done, todo, upcoming, sc):
    first = (s.get("name") or "").split(" ")[0]
    lines = [f"Here's your week{', ' + first if first else ''}."]
    if done:
        lines.append("Kite did: " + "; ".join(d["title"] for d in done) + ".")
    if todo:
        lines.append("Your top step: " + todo[0]["title"] + ".")
    if upcoming:
        u = upcoming[0]
        lines.append(f"Next date: {u['title']} in {u['in_days']} days" + ("" if u["confirmed"] else " (expected)") + ".")
    if sc.get("prep"):
        lines.append(f"Prep level {sc['prep']['score']}/100 ({sc['prep']['band']}). Biggest gain: {sc['prep']['tip']['text'].lower()}.")
    lines.append(f"Journey readiness {sc['readiness']['score']}/100.")
    return " ".join(lines)


def daily():
    """For the scheduler / daily job: run Autopilot for students who switched it on."""
    n = 0
    for r in db.q("SELECT id FROM students WHERE json_extract(prefs, '$.autopilot')=1 OR json_extract(prefs, '$.autopilot')='true'"):
        try:
            run(r["id"])
            n += 1
        except Exception:
            continue
    return n
