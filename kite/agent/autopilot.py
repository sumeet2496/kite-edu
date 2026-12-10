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
    # college list: Kite builds it from the shortlisted courses and keeps it topped up (the student removes what they don't want)
    from .. import flow
    kite_saved = db.q1("SELECT COUNT(*) n FROM saved_colleges WHERE student_id=? AND added_by='kite'", (st["sid"],))["n"]
    removed = set((st["prefs"].get("removed_colleges") or []))
    if st["paths"] and st["saved"] < 6 and kite_saved < 8:
        cands = [c for c in flow.college_candidates(s) if c["course_id"] not in removed][: 6 - st["saved"]]
        if cands:
            def fill(cands=cands):
                for c in cands:
                    db.ex("INSERT OR IGNORE INTO saved_colleges(student_id, course_id, bucket, added_by, note) VALUES (?,?,?,?,?)",
                          (st["sid"], c["course_id"], {"reach": "dream", "safe": "safe"}.get(c["chance"], "target"), "kite", "Added by Kite from your courses"))
            steps.append(("auto", f"Build your college list ({len(cands)} added)", "Colleges for the courses you shortlisted; remove any you don't want", "home", fill))
    # exams: whatever the saved colleges admit through (no separate step for the student)
    if st["consent"]:
        elig = {r["exam_id"]: r["status"] for r in rules.check_eligibility(s)["results"]}
        needed = []
        for r in db.q("""SELECT DISTINCT c.exam_id FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                         WHERE sc.student_id=? AND c.exam_id IS NOT NULL""", (st["sid"],)):
            e = r["exam_id"]
            if e not in st["exams"] and elig.get(e) not in (None, "not_eligible") and e not in needed:
                needed.append(e)
        for e in needed[:5]:
            steps.append(("auto", f"Track {name(e)}", "Colleges on your list admit through it; dates and reminders are on", "calendar",
                          (lambda e=e: tools.run("add_exam", st["sid"], {"exam_id": e}))))
    # study plan for the main exam
    plan_exam = next((e for e in st["exams"] if e in prep.SYLLABUS), None)
    if not st["plan"] and plan_exam:
        hours = float(st["prefs"].get("study_hours") or 4)
        all_ex = [e for e in st["exams"] if e in prep.SYLLABUS] or [plan_exam]
        label = "all your exams" if len(all_ex) > 1 else name(plan_exam)
        steps.append(("auto", f"Make a study plan for {label}", f"One week-by-week plan, {hours:g} hours a day", "prep",
                      lambda: prep.build_combined(st["sid"], all_ex, hours_per_day=hours)))
    # level and mocks
    soon = db.q1("""SELECT MIN(ev.date) d FROM exam_events ev JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                    WHERE ev.kind='exam' AND ev.date >= ?""", (st["sid"], dt.date.today().isoformat()))["d"]
    near = bool(soon) and (dt.date.fromisoformat(soon) - dt.date.today()).days <= 120
    if not st["has_level"] and st["plan"] and near:  # mock scores only once the plan exists and an exam is close
        steps.append(("ask", "Log your mock scores as you take them", "Kite adjusts your study plan and college list from them", "prep/mocks", None))
    elif st["has_level"] and st["saved"] == 0:
        steps.append(("auto", "Build your college list", "A balanced mix of dream, target and safe colleges at your level", "colleges",
                      lambda: _build_college_list(s)))
    if st["plan"] and (not st["last_mock"] or st["last_mock"] < (dt.date.today() - dt.timedelta(days=14)).isoformat()):
        steps.append(("ask", "Take a full mock this week", "No mock in the last two weeks; regular mocks are the best predictor of results", "prep", None))
    # documents and forms: always the student's job (Kite never submits)
    steps += _adapt_after_mocks(s, st)
    if st["consent"]:
        steps += _phase_steps(s, st)
        steps += _document_and_form_steps(s, st)
    from .. import experts
    for c in (experts.checkpoints(s) if experts.live() else []):
        if not c["requested"] and (c["required"] or len(steps) < 4):
            steps.insert(0 if c["required"] else len(steps), ("ask", f"🙋 {c['title']}", c["why"], "ask/expert", None))
    return steps


def _phase_steps(s, st):
    """Follow each exam past the form: exam day, result, counselling, seat. The platform moves on as the student does."""
    from .. import counselling
    out = []
    today = dt.date.today().isoformat()
    scores = db.jload(s.get("scores"), {}) or {}
    order = ["planned", "form_started", "submitted", "admit_card", "appeared", "result", "offer", "accepted", "joined"]
    for e in st["exams"]:
        name = (db.q1("SELECT name FROM exams WHERE id=?", (e,)) or {}).get("name", e)
        app = db.q1("SELECT status FROM applications WHERE student_id=? AND exam_id=?", (s["id"], e)) or {}
        rank = order.index(app.get("status")) if app.get("status") in order else 0
        last = lambda kind: db.q1("SELECT MAX(COALESCE(end_date, date)) d FROM exam_events WHERE exam_id=? AND kind=? AND COALESCE(end_date, date) < ?",  # noqa: E731
                                  (e, kind, today))["d"]
        if last("exam") and rank < order.index("appeared"):
            out.append(("ask", f"Did you write {name}?", "The exam date has passed. Mark it, and log your score so Kite can update your colleges", f"exam/{e}", None))
        if last("result") and rank < order.index("result") and rank >= order.index("appeared"):
            out.append(("ask", f"Add your {name} result", "Results are out. Your real rank replaces Kite's estimates everywhere", f"exam/{e}", None))
        has_score = any(scores.get(e, {}).get(k) is not None for k in ("rank", "percentile", "score"))
        if has_score and rank < order.index("offer"):
            routes = [r["route"] for r in db.q("""SELECT route, COUNT(*) n FROM courses WHERE exam_id=? AND route IS NOT NULL
                                                  GROUP BY route ORDER BY n DESC LIMIT 1""", (e,))]
            if routes and not db.q1("SELECT 1 FROM choice_lists WHERE student_id=? AND route=?", (s["id"], routes[0])):
                route = routes[0]

                def draft(route=route):
                    cl = counselling.build_choice_list(s, route, (db.jload(s.get("prefs"), {}) or {}).get("counselling"))
                    if cl["items"]:
                        counselling.save_choice_list(s["id"], route, cl["items"])
                    return cl
                out.append(("auto", f"Draft your {route} choice list", f"Built from your {name} result and last year's closing ranks; review and reorder it before counselling", "counsel", draft))
        if app.get("status") == "offer":
            out.append(("ask", f"Decide on your {name} seat offer", "Accept (freeze/float/slide), pay the seat fee and upload documents before the deadline", "counsel", None))
        if app.get("status") == "accepted":
            out.append(("ask", "Get ready to join college", "Fee payment, document verification, hostel and scholarship forms", "docs", None))
    return out


STATE_CET = {"Maharashtra": "mht-cet", "Karnataka": "kcet", "West Bengal": "wbjee", "Telangana": "ts-eapcet", "Andhra Pradesh": "ap-eapcet",
             "Kerala": "keam", "Gujarat": "gujcet", "Odisha": "ojee", "Bihar": "bcece", "Tamil Nadu": "tnea"}


def _adapt_after_mocks(s, st):
    """In the background: once mock scores come in, change the plan or the path when they say so."""
    out = []
    sid = st["sid"]
    m = prep.mock_summary(sid)
    if not m["tests"]:
        return out
    plan = st["plan"]
    weak = sorted(m.get("weak_subjects") or [])
    if plan and weak and sorted(plan.get("weak") or []) != weak:
        exams = plan.get("exams") or [plan.get("exam_id")]
        hours = float(plan.get("daily", {}).get("hours_per_day") or 4)
        out.append(("auto", f"Rebalance your study plan towards {', '.join(weak)}", "Your recent mocks show these need more time; topics you've finished stay ticked", "prep",
                    lambda: prep.build_combined(sid, exams, hours_per_day=hours, weak=weak, carry_progress=True)))
    if st["has_level"] and st["saved"]:
        from .. import backup
        pb = backup.plan_b(s)
        if pb["trigger"]:
            # Plan B, acted on: Kite adds colleges the same exams can get the student into, and tracks the home-state exam.
            # Both are reversible (remove / untrack), and Kite never re-adds what the student removed.
            removed = set(st["prefs"].get("removed_colleges") or [])
            safe = [c for c in (pb.get("same_exams") or []) if c["course_id"] not in removed][:3]
            planb_count = db.q1("SELECT COUNT(*) n FROM saved_colleges WHERE student_id=? AND note LIKE 'Plan B%'", (sid,))["n"]
            if safe and planb_count < 4:
                def add_safe(safe=safe):
                    for c in safe:
                        db.ex("INSERT OR IGNORE INTO saved_colleges(student_id, course_id, bucket, added_by, note) VALUES (?,?,?,?,?)",
                              (sid, c["course_id"], "safe", "kite", f"Plan B: in reach at your mock level ({c['chance']})"))
                out.append(("auto", f"Plan B: add {len(safe)} college(s) your exams can get you", pb["reason"], "home/lists", add_safe))
            he = pb.get("home_exam")
            done_exams = set(st["prefs"].get("plan_b_exams") or [])
            if he and he["id"] not in done_exams:
                def track_home(he=he):
                    tools.run("add_exam", sid, {"exam_id": he["id"]})
                    tools.update_profile_fields(sid, {"prefs": {"plan_b_exams": sorted(done_exams | {he["id"]})}})
                out.append(("auto", f"Plan B: track {he['name']} as a backup", he["why"], f"exam/{he['id']}", track_home))
            if pb.get("other_paths"):
                names = ", ".join(p["name"].split(" (")[0] for p in pb["other_paths"][:2])
                out.append(("ask", "Look at other courses that match what you enjoy", f"For example {names}. Shortlist one and Kite adds its colleges and exams", "home", None))
    if m.get("trend") == "dropping" and len(m["tests"]) >= 3:
        out.append(("ask", "Your last mocks dropped", "Slow down on new topics this week: revise, redo mistakes and take one full mock", "prep/mocks", None))
    return out


def _closes(days):
    return "closes today" if days <= 0 else ("closes tomorrow" if days == 1 else f"closes in {days} days")


def _document_and_form_steps(s, st):
    """Documents and forms: Kite chases the deadlines (reminders, form answers ready); uploading and submitting stay with the student."""
    from .. import autofill, documents, reminders
    out = []
    v = documents.vault(s)
    missing = [i for i in v["items"] if i["mandatory"] and i["status"] in ("missing", "fix", "expired")]
    for i in [i for i in missing if i["urgent"]][:3]:
        d = i["next_deadline"]
        verb = {"missing": "Upload", "fix": "Fix", "expired": "Renew"}[i["status"]]
        why = f"The {d['exam']} form {_closes(d['days'])}"
        if i["status"] == "missing" and i["days_to_get"] > 3:
            why += f"; getting it usually takes about {i['days_to_get']} days"
        out.append(("ask", f"{verb} your {i['label'].lower()}", why, "docs", None))
    if missing and not any(i["urgent"] for i in missing):
        out.append(("ask", f"Upload your {missing[0]['label'].lower()}", f"{len(missing)} mandatory document(s) not ready yet; some take weeks to get", "docs", None))
    # one reminder before each form deadline for every mandatory document still missing
    sent = set(st["prefs"].get("doc_reminders") or [])
    for i in missing:
        d = i["next_deadline"]
        if not d or d["days"] < 2:
            continue
        key = f"{i['doc_type']}:{d['exam_id']}:{d['date']}"
        if key in sent:
            continue
        when = max(dt.date.today() + dt.timedelta(days=1), dt.date.fromisoformat(d["date"]) - dt.timedelta(days=7))
        text = f"Upload your {i['label']} in Kite: {d['exam']} ({d['title']}) is due {d['date']}."

        def remind(text=text, when=when, key=key):
            reminders.add_custom(s["id"], text, f"{when.isoformat()}T09:00")
            st["new_doc_reminders"].append(key)
        out.append(("auto", f"Set a reminder for your {i['label'].lower()}", f"On {when.strftime('%d %b')}, before the {d['exam']} form closes", "docs", remind))
    # forms that close within a month and aren't ready: say exactly what's left
    for f in (autofill.readiness(s, e) for e in st["exams"]):
        if f and f["deadline"] and f["deadline"]["days"] <= 30 and f["percent"] < 100:
            left = [m["label"] for m in f["missing"][:3]] + [d["label"] for d in f["documents"] if d["status"] not in ("ready", "expiring")][:2]
            out.append(("ask", f"Get your {f['exam']} form ready ({f['percent']}% now)",
                        f"Registration {'is open and ' if f['deadline']['open_now'] else ''}{_closes(f['deadline']['days'])}. Still needed: {', '.join(left) or 'a final check'}",
                        "apply", None))
    return out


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


def run(student_id, act=True, _again=True):
    """One agent loop. act=False only plans (a preview). If acting changed the picture (e.g. a college list was just built,
    so there are now exams to track), Kite looks once more straight away."""
    s = tools.get_student(student_id)
    st = _state(s)
    st["new_doc_reminders"] = []
    steps = plan_steps(s, st)
    if not st["class10"]:  # step by step: Kite only acts on steps the student has reached in the flow
        from .. import flow
        reached = set(flow.compute(s)["reached"])
        needs = (("Track ", "colleges"), ("Make a study plan", "plan"), ("Build your college list", "colleges"))  # the choosing steps
        steps = [x for x in steps if x[0] != "auto" or next((stp for pre, stp in needs if x[1].startswith(pre)), None) in reached | {None}]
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
    if st["new_doc_reminders"]:
        tools.update_profile_fields(student_id, {"prefs": {"doc_reminders": sorted(set(st["prefs"].get("doc_reminders") or []) | set(st["new_doc_reminders"]))}})
    if act and _again and any(d["title"].startswith(("Build your college list", "Plan B: add")) for d in done):
        second = run(student_id, act=True, _again=False)  # the new colleges' entrance exams get tracked in the same go
        done += second["done"]
        todo = second["todo"]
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
    from .. import flow
    reached = set(flow.compute(s)["reached"]) if (s.get("class_level") or 12) > 10 else set()
    if sc.get("prep") and "plan" in reached:  # prep level only once colleges are chosen and a plan exists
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
