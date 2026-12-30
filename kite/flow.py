"""A shared discovery-first dashboard flow. Each step unlocks after the previous one is complete.
Class 10 keeps age-appropriate stream and board steps; all other students share the same admissions roadmap.
Students can skip a step; it comes back later."""
import datetime as dt

from . import after10, backup, calibre, catalog, db, documents, prep, rules

STEPS = [
    ("interests", "Start with what you enjoy", "Pick a few things; Kite will show paths you may not know yet"),
    ("shortlist", "Explore careers and courses", "See where each path could take you"),
    ("colleges", "Your college list", "Compare colleges and the entry routes they publish for your courses"),
    ("exams", "Choose entrance exams", "Track the exams connected to the courses you like"),
    ("prep", "Prepare at your pace", "Use syllabi, official resources and mock scores"),
    ("documents", "Get your documents ready", "Some certificates take weeks"),
    ("forms", "Fill your application forms", "Before each deadline"),
    ("exam_day", "Exam day", "Admit card, centre and last-week revision"),
    ("results", "Results and counselling", "Your real rank, choice list and seat"),
]
STEPS_10 = [
    ("interests", "Start with what you enjoy", "Pick a few things; Kite will show routes you may not know yet"),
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
        shortlist = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))
                     if r["path_id"] in catalog.DISCOVERY_PATH_BY_ID]
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
                 if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
        mock_count = db.q1("SELECT COUNT(*) n FROM mock_tests WHERE student_id=? AND exam_id NOT IN (?,?,?)",
                           (sid, *catalog.EXCLUDED_EXAMS))["n"]
        apps = {r["exam_id"]: r["status"] for r in db.q("SELECT exam_id, status FROM applications WHERE student_id=? AND exam_id IS NOT NULL", (sid,))
                if r["exam_id"] not in catalog.EXCLUDED_EXAMS}
        vs = documents.vault(s)["summary"] if s.get("consent_status") == "granted" else {"mandatory_total": 0, "mandatory_ready": 0}
        saved = db.q1("""SELECT COUNT(*) n FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                         WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?))""",
                      (sid, *catalog.EXCLUDED_EXAMS))["n"]
        best = max([_status_rank(v) for v in apps.values()] or [-1])
        done = {
            "interests": bool(interests or goals),
            "shortlist": len(shortlist) >= 1 and bool(prefs.get("shortlist_confirmed") or prefs.get("colleges_confirmed")),
            "colleges": saved >= 3 and bool(prefs.get("colleges_confirmed")),
            "exams": bool(exams),
            "prep": bool(mock_count),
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
    current_panel = panel(s, current["id"]) if current else {"kind": "done"}
    mock_review = panel(s, "exams") if not ten and mock_count else None
    return {"steps": out, "current": current["id"] if current else None, "stage": ci, "done": sum(1 for x in out if x["done"]), "total": len(out),
            "panel": current_panel, "class10": ten, "mock_route": False, "mock_review": mock_review,
            "reached": [x["id"] for x in out[:ci + 1]]}


def panel(s, step):
    """Everything the dashboard needs to finish this step in place."""
    sid = s["id"]
    prefs = _prefs(s)
    if step == "interests":
        return {"kind": "interests", "interests": catalog.INTEREST_LABELS, "goals": [
            "technology", "health-sciences", "pharmacy", "law", "design", "management",
            "liberal-arts", "science", "commerce", "agriculture", "education",
            "hospitality", "aviation", "public-service", "sports",
        ]}
    if step == "shortlist":
        tags = db.jload(s.get("interests"), []) or []
        goals = db.jload(s.get("goals"), []) or []
        short = {r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))}
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")
                 if e["id"] not in catalog.EXCLUDED_EXAMS}
        opts = catalog.options_for(s.get("stream"), tags, goals)
        opts = sorted(opts, key=lambda o: (not (o["id"] in short), -o.get("match", 0), o["name"]))  # every course for the stream; shortlist as many as you like
        return {"kind": "shortlist", "count": len(short), "options": [
            {"id": o["id"], "name": o["name"], "field": o["field"], "duration": o["duration"], "careers": o["careers"][:3],
             "exams": [names.get(e, e) for e in o["exams"][:3]], "shortlisted": o["id"] in short, "fit": o.get("match", 0) > 0} for o in opts]}
    if step == "exams":
        short = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))]
        tracked = {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))}
        elig = {r["exam_id"]: r for r in rules.check_eligibility(s)["results"]}
        exam_names = {r["id"]: r["name"] for r in db.q("SELECT id,name FROM exams WHERE status='approved'")
                       if r["id"] not in catalog.EXCLUDED_EXAMS}
        want = []
        for p in short:
            for e in (catalog.PATH_BY_ID.get(p) or {}).get("exams", []):
                if e not in catalog.EXCLUDED_EXAMS and e not in want:
                    want.append(e)
        for g in db.jload(s.get("goals"), []) or []:
            for e in rules.GOAL_EXAMS.get(g, [])[:4]:
                if e not in catalog.EXCLUDED_EXAMS and e not in want:
                    want.append(e)
        today = dt.date.today().isoformat()
        out = []
        for e in want[:10]:
            r = elig.get(e)
            if not r or r["status"] == "not_eligible":
                continue
            ev = db.q1("SELECT title, COALESCE(end_date, date) d FROM exam_events WHERE exam_id=? AND COALESCE(end_date, date) >= ? ORDER BY d LIMIT 1", (e, today))
            out.append({"id": e, "name": (r or {}).get("name") or exam_names.get(e, e),
                        "status": (r or {}).get("status", "unknown"), "next": ev,
                        "tracked": e in tracked,
                        "max": calibre.MODELS.get(e, {}).get("max"),
                        "for": [catalog.PATH_BY_ID[p]["name"] for p in short
                                if e in (catalog.PATH_BY_ID.get(p) or {}).get("exams", [])][:2]})
        mock_rows = db.q("SELECT DISTINCT exam_id FROM mock_tests WHERE student_id=?", (sid,))
        mock_exams = {r["exam_id"] for r in mock_rows if r["exam_id"] not in catalog.EXCLUDED_EXAMS}
        cutoff_check = None
        if mock_exams:
            matches = rules.college_matches(s, limit=None, include_unrated=True)
            official = [m for m in matches if m["exam_id"] in mock_exams and m["closing_last_round"] is not None
                        and not m["data_is_sample"] and m["metric"] != "holistic"]
            assessed = [m for m in official if m["chance"] in ("safe", "target", "reach", "unlikely")]
            good_fit = [m for m in assessed if m["chance"] in ("safe", "target")]
            status = "within_cutoffs" if good_fit else ("below_cutoffs" if assessed else "no_assessed_cutoffs")
            sources = []
            seen_sources = set()
            for m in official:
                url = m.get("cutoff_source")
                if url and url not in seen_sources:
                    seen_sources.add(url)
                    sources.append({"url": url, "year": m["last_year"]})
            cutoff_check = {"status": status, "good_fit_count": len(good_fit), "assessed_count": len(assessed),
                            "sources": sources, "cutoffs": prep.official_cutoffs(s, mock_exams, matches, limit=12)}
        alternatives = []
        explore_other_options = prefs.get("explore_other_options")
        if explore_other_options or (cutoff_check and cutoff_check["status"] == "below_cutoffs"):
            tags = db.jload(s.get("interests"), []) or []
            short_set = set(short)
            alternatives = [{"id": o["id"], "name": o["name"], "field": o["field"], "duration": o["duration"]}
                            for o in catalog.options_for(s.get("stream"), tags)
                            if o["id"] not in short_set][:5]
        return {"kind": "exams", "exams": out, "mock_route": False, "exam_purpose": None,
                "mock_exams": sorted(mock_exams), "cutoff_check": cutoff_check,
                "explore_other_options": bool(explore_other_options),
                "alternative_courses": alternatives}
    if step == "prep":
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
                 if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
        mocks = db.q1("SELECT COUNT(*) n FROM mock_tests WHERE student_id=? AND exam_id NOT IN (?,?,?)",
                      (sid, *catalog.EXCLUDED_EXAMS))["n"]
        return {"kind": "prep", "exams": exams, "mocks": mocks}
    if step == "level":
        exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
                 if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        mockable = [{"id": e, "name": names.get(e, e), "max": calibre.MODELS[e]["max"]} for e in exams if e in calibre.MODELS]
        return {"kind": "level", "exams": mockable, "diagnostic": calibre.diagnostic_track(s)}
    if step == "colleges":
        cands, total_eligible = college_candidates(s, limit=50, with_total=True)
        mine = db.q("""SELECT sc.course_id, sc.bucket, sc.added_by, c.name course, c.exam_id, c.route, c.metric,
                              co.name college, co.city, co.state, co.nirf_rank
                       FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id JOIN colleges co ON co.id=c.college_id
                       WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?)) ORDER BY sc.added_at""",
                    (sid, *catalog.EXCLUDED_EXAMS))
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")
                 if e["id"] not in catalog.EXCLUDED_EXAMS}
        fit = backup.college_fit_check(s)
        if mine:
            import json as _json
            goals = rules.student_goals(s)
            s2 = dict(s, goals=_json.dumps(goals)) if goals else s
            live = {m["course_id"]: m for m in rules.college_matches(s2, limit=None, include_unrated=True)}
            for r in mine:
                m = live.get(r["course_id"]) or {}
                r.update(chance=m.get("chance"), closing_last_round=m.get("closing_last_round"), last_year=m.get("last_year"))
        tracked = {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
                   if r["exam_id"] not in catalog.EXCLUDED_EXAMS}
        needed = []
        for r in mine:
            if r["exam_id"] and r["exam_id"] not in needed and r["exam_id"] in names:
                needed.append(r["exam_id"])
        cand_exams = []
        seen_ce = set()
        for c in cands:
            eid = c.get("exam_id")
            if eid and eid not in seen_ce and eid in names:
                seen_ce.add(eid)
                cand_exams.append({"id": eid, "name": names[eid]})
        return {"kind": "colleges", "saved": len(mine), "mine": mine, "colleges": cands, "total_eligible": total_eligible,
                "exam_options": cand_exams, "level_known": calibre.summary(s)["has_signal"], "fit_check": fit,
                "exams": [{"id": e, "name": names[e], "tracked": e in tracked} for e in needed]}
    if step == "documents":
        items = [i for i in documents.vault(s)["items"] if i["mandatory"] and i["status"] != "ready"][:5]
        return {"kind": "documents", "items": [{k: i[k] for k in ("doc_type", "label", "status", "why", "next_deadline", "how_to_get", "urgent")} for i in items]}
    if step == "forms":
        from . import autofill
        forms = [f for f in (autofill.readiness(s, r["exam_id"]) for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
                             if r["exam_id"] not in catalog.EXCLUDED_EXAMS) if f]
        forms = [f for f in forms if _status_rank((f.get("application") or {}).get("status")) < 2]
        forms.sort(key=lambda f: (f["deadline"] or {}).get("date") or "9999")
        return {"kind": "forms", "forms": [{k: f[k] for k in ("exam_id", "exam", "percent", "deadline", "official_url")} | {"missing": [m["label"] for m in f["missing"]][:3]} for f in forms[:4]]}
    if step in ("exam_day", "results"):
        rows = [r for r in db.q("""SELECT a.exam_id, e.name, a.status FROM applications a JOIN exams e ON e.id=a.exam_id WHERE a.student_id=?""", (sid,))
                if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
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


def college_candidates(s, limit=50, with_total=False):
    """Colleges for the courses the student shortlisted: the courses' entrance exams decide which colleges count,
    plus merit and own-test colleges in the same fields. Not yet saved, diversified across shortlisted routes."""
    import json as _json
    from .features import branch_match
    sid = s["id"]
    saved = {r["course_id"] for r in db.q("SELECT course_id FROM saved_colleges WHERE student_id=?", (sid,))}
    exams, goals = set(), set(db.jload(s.get("goals"), []) or [])
    for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,)):
        p = catalog.DISCOVERY_PATH_BY_ID.get(r["path_id"]) or {}
        exams |= set(p.get("exams") or [])
        goals |= {g for k, g in rules.FIELD_GOAL.items() if k in p.get("field", "")}
        if "Pharm" in p.get("name", ""):
            goals.add("pharmacy")
    exams |= {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))
              if r["exam_id"] not in catalog.EXCLUDED_EXAMS}
    s2 = dict(s, goals=_json.dumps(sorted(goals)))
    all_matches = rules.college_matches(s2, limit=None, include_unrated=True)
    m = [r for r in all_matches
         if (r["exam_id"] in exams or r["route"] in ("College merit", "Private") or r["metric"] == "holistic")
         and r["course_id"] not in saved and r["chance"] != "unlikely"]
    branches = _prefs(s).get("branches") or []
    if branches:
        m = [r for r in m if branch_match(r["course"], branches)] or m
    home = s.get("domicile_state")
    seen, unique = set(), []
    order = {"target": 0, "safe": 1, "reach": 2}
    demand = lambda x: (0 if x["closing_last_round"] is None else (-x["closing_last_round"] if x["metric"] == "percentile" else x["closing_last_round"]))  # noqa: E731
    for r in sorted(m, key=lambda x: (not x["preferred"], order.get(x["chance"], 3), x["state"] != home, x["nirf_rank"] or 9999, demand(x))):
        if r["college"] in seen:
            continue
        seen.add(r["college"])
        unique.append(r)

    # Interleave across exam/route buckets so multi-course shortlists show a balanced mix of top colleges
    buckets = {}
    for r in unique:
        key = r["exam_id"] or r["route"] or "other"
        buckets.setdefault(key, []).append(r)
    rows = []
    keys = list(buckets.keys())
    idx = 0
    while len(rows) < limit and any(idx < len(buckets[k]) for k in keys):
        for k in keys:
            if idx < len(buckets[k]):
                r = buckets[k][idx]
                rows.append({k2: r[k2] for k2 in ("course_id", "college", "course", "city", "state", "type", "chance",
                                                   "closing_last_round", "last_year", "metric", "fee_lakh_per_year",
                                                   "nirf_rank", "exam_id", "quota", "route", "goal")})
                if len(rows) >= limit:
                    break
        idx += 1
    if with_total:
        return rows, len(all_matches)
    return rows


def confirm_colleges(s):
    from . import tools
    tools.update_profile_fields(s["id"], {"prefs": {"colleges_confirmed": True}})


def confirm_shortlist(s):
    from . import tools
    tools.update_profile_fields(s["id"], {"prefs": {"shortlist_confirmed": True}})
