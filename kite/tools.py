"""Tools the agents can call. Every factual answer goes through these, which read the
verified database. Each result carries `sources` so the agent can cite them."""
import datetime as dt
import json

from . import autofill, catalog, counselling, db, documents, prep, reminders, rules

EDITABLE = {"interests", "name", "dob", "gender", "class_level", "board", "stream", "marks_10", "marks_12", "marks_pcm", "marks_pcb",
            "category", "domicile_state", "pwd", "budget_lakh", "goals", "language", "parent_name", "scores", "subjects", "prefs",
            "income_lakh", "city"}


def get_student(student_id):
    return db.q1("SELECT * FROM students WHERE id=?", (student_id,))


def public_profile(s):
    hidden = {"token", "parent_token", "consent_token", "password_hash"}
    out = {k: v for k, v in s.items() if k not in hidden}
    out["has_login"] = bool(s.get("password_hash"))
    for k in ("goals", "scores", "subjects", "interests", "prefs"):
        out[k] = db.jload(out.get(k), out.get(k))
    if out.get("aadhaar_last4"):
        out["aadhaar"] = "XXXX-XXXX-" + out.pop("aadhaar_last4")
    return out


def update_profile_fields(student_id, fields):
    clean = {}
    for k, v in (fields or {}).items():
        if k not in EDITABLE:
            continue
        if k in ("goals", "scores", "subjects", "interests", "prefs") and not isinstance(v, str):
            if k == "scores":  # merge, don't overwrite other exams
                cur = db.jload(get_student(student_id).get("scores"), {}) or {}
                for ex_id, vals in (v or {}).items():
                    cur.setdefault(ex_id, {}).update(vals or {})
                v = cur
            if k == "prefs":  # merge preference answers
                cur = db.jload(get_student(student_id).get("prefs"), {}) or {}
                cur.update(v or {})
                v = cur
            v = json.dumps(v)
        clean[k] = v
    if clean:
        sets = ", ".join(f"{k}=?" for k in clean)
        db.ex(f"UPDATE students SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?", (*clean.values(), student_id))
    return list(clean)


# ---------------- tool implementations ----------------

def t_get_profile(sid, **_):
    return {"profile": public_profile(get_student(sid))}


def t_update_profile(sid, fields=None, **_):
    changed = update_profile_fields(sid, fields)
    return {"updated": changed, "profile": public_profile(get_student(sid))}


def t_check_eligibility(sid, exam_ids=None, **_):
    res = rules.check_eligibility(get_student(sid), exam_ids)
    srcs = sorted({u for r in res["results"] for u in r["sources"]})
    return {**res, "sources": srcs}


def t_find_colleges(sid, goal=None, max_fee_lakh=None, limit=15, **_):
    m = rules.college_matches(get_student(sid), goal, max_fee_lakh, limit=limit)
    return {"colleges": m, "sources": sorted({x["cutoff_source"] for x in m}),
            "note": "Chance bands compare your score to last year's cut-offs; they are estimates, never guarantees."}


def t_route_plan(sid, **_):
    plan = rules.route_plan(get_student(sid))
    return {**plan, "sources": sorted({e["source_url"] for e in plan["events"]})}


def t_get_calendar(sid, exam_ids=None, upcoming_only=True, **_):
    if not exam_ids:
        exam_ids = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))]
    if not exam_ids:
        exam_ids = [e["id"] for e in db.q("SELECT id FROM exams")]
    ev = rules.get_calendar(exam_ids, dt.date.today().isoformat() if upcoming_only else None)
    return {"events": ev, "sources": sorted({e["source_url"] for e in ev})}


def t_add_exam(sid, exam_id, **_):
    if not db.q1("SELECT id FROM exams WHERE id=?", (exam_id,)):
        return {"error": f"unknown exam {exam_id}"}
    db.ex("INSERT OR IGNORE INTO student_exams(student_id, exam_id) VALUES (?,?)", (sid, exam_id))
    n = reminders.schedule_for_student_exam(sid, exam_id)
    if not db.q1("SELECT id FROM applications WHERE student_id=? AND exam_id=?", (sid, exam_id)):
        name = db.q1("SELECT name FROM exams WHERE id=?", (exam_id,))["name"]
        nxt = db.q1("SELECT MIN(COALESCE(end_date,date)) AS d FROM exam_events WHERE exam_id=? AND COALESCE(end_date,date)>=?",
                    (exam_id, dt.date.today().isoformat()))
        db.ex("INSERT INTO applications(student_id,target,exam_id,status,next_deadline) VALUES (?,?,?,?,?)",
              (sid, name, exam_id, "planned", nxt["d"] if nxt else None))
    return {"added": exam_id, "reminders_scheduled": n}


def t_set_reminder(sid, text, date, time="09:00", **_):
    rid = reminders.add_custom(sid, text, f"{date}T{time}:00")
    return {"reminder_id": rid, "send_at": f"{date} {time}"}


def t_document_checklist(sid, **_):
    return {"checklist": documents.checklist(get_student(sid)), "validity_rules": documents.VALIDITY}


def t_get_form_guide(sid, exam_id, **_):
    g = db.q1("SELECT * FROM form_guides WHERE exam_id=?", (exam_id,))
    exam = db.q1("SELECT name, official_url, photo_spec, documents FROM exams WHERE id=?", (exam_id,))
    if not g:
        return {"error": f"No form guide yet for {exam_id}.", "official_url": exam["official_url"] if exam else None,
                "sources": [exam["official_url"]] if exam else []}
    return {"exam": exam["name"], "portal_url": g["portal_url"], "steps": db.jload(g["steps"]),
            "common_mistakes": db.jload(g["common_mistakes"]), "photo_spec": db.jload(exam["photo_spec"]),
            "documents": db.jload(exam["documents"]), "is_sample": bool(g["is_sample"]),
            "autofill_available": bool(db.q1("SELECT 1 AS x FROM portal_field_maps WHERE portal_id=?", (exam_id,))),
            "sources": [g["source_url"]]}


def t_prepare_autofill(sid, portal_id, **_):
    return autofill.prepare(get_student(sid), portal_id)


def t_model_counselling(sid, route, preferences=None, simulate=True, **_):
    s = get_student(sid)
    cl = counselling.build_choice_list(s, route, preferences)
    if simulate and cl["items"]:
        cl["simulation"] = counselling.simulate_rounds(s, cl["items"])
    cl["choice_list_id"] = counselling.save_choice_list(sid, route, cl["items"])
    cl["sources"] = sorted({i["cutoff_source"] for i in cl["items"]})
    return cl


def t_search_notices(sid, query, exam_id=None, **_):
    terms = " OR ".join(w for w in "".join(ch if ch.isalnum() or ch == " " else " " for ch in query).split() if len(w) > 2)
    if not terms:
        return {"results": []}
    sql = """SELECT n.id, n.exam_id, n.title, n.url, n.published_on, snippet(notices_fts, 1, '', '', '…', 40) AS quote, n.body
             FROM notices_fts JOIN notices n ON n.id = notices_fts.rowid
             WHERE notices_fts MATCH ? AND n.status='approved' {} ORDER BY rank LIMIT 4"""
    args = [terms]
    extra = ""
    if exam_id:
        extra, args = "AND n.exam_id=?", [terms, exam_id]
    rows = db.q(sql.format(extra), tuple(args))
    return {"results": rows, "sources": [r["url"] for r in rows],
            "note": None if rows else "No official notice in Kite's database answers this. Say you're not sure and give the official link."}


def t_find_scholarships(sid, **_):
    m = rules.scholarship_matches(get_student(sid))
    return {"scholarships": m, "sources": [x["official_url"] for x in m]}


def t_list_applications(sid, **_):
    return {"applications": db.q("SELECT * FROM applications WHERE student_id=? ORDER BY next_deadline", (sid,))}


def t_update_application(sid, target, status=None, application_no=None, next_deadline=None, notes=None, fee_paid=None, **_):
    row = db.q1("SELECT * FROM applications WHERE student_id=? AND (target=? OR exam_id=?)", (sid, target, target))
    if not row:
        aid = db.ex("INSERT INTO applications(student_id,target,status) VALUES (?,?,?)", (sid, target, status or "planned"))
        row = db.q1("SELECT * FROM applications WHERE id=?", (aid,))
    upd = {k: v for k, v in dict(status=status, application_no=application_no, next_deadline=next_deadline,
                                 notes=notes, fee_paid=fee_paid).items() if v is not None}
    if upd:
        db.ex(f"UPDATE applications SET {', '.join(k+'=?' for k in upd)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
              (*upd.values(), row["id"]))
    return {"application": db.q1("SELECT * FROM applications WHERE id=?", (row["id"],))}


def t_hand_to_expert(sid, reason, summary, choice_list_id=None, **_):
    s = get_student(sid)
    paid = s["plan"] == "counselling_pro"
    tid = db.ex("INSERT INTO expert_tickets(student_id,reason,summary,choice_list_id) VALUES (?,?,?,?)",
                (sid, reason, summary, choice_list_id))
    if choice_list_id:
        db.ex("UPDATE choice_lists SET status='expert_review' WHERE id=?", (choice_list_id,))
    return {"ticket_id": tid, "priority": "paid" if paid else "standard",
            "message": ("A Kite counsellor will review this and reply here." if paid else
                        "A counsellor will look at this and reply here.")}


def t_explore_options(sid, stream=None, **_):
    st = get_student(sid)
    stream = stream or st.get("stream")
    opts = catalog.options_for(stream, db.jload(st.get("interests"), []), db.jload(st.get("goals"), []))
    return {"stream": stream, "options": [{k: o[k] for k in ("id", "name", "field", "duration", "exams", "careers", "where", "match") if k in o} for o in opts]}


def t_shortlist(sid, path_id, **_):
    if path_id not in catalog.PATH_BY_ID:
        return {"error": f"unknown path {path_id}"}
    db.ex("INSERT OR IGNORE INTO shortlist(student_id, path_id) VALUES (?,?)", (sid, path_id))
    return {"shortlisted": catalog.PATH_BY_ID[path_id]["name"], "exams": catalog.PATH_BY_ID[path_id]["exams"]}


def t_study_plan(sid, exam_id, hours_per_day=4, weak=None, strong=None, **_):
    return prep.build_plan(sid, exam_id, None, hours_per_day, strong, weak)


def t_log_mock(sid, exam_id, score, max_score, subject_scores=None, **_):
    return prep.log_mock(sid, exam_id, score, max_score, subject_scores)


REGISTRY = {
    "get_profile": (t_get_profile, "Read the student's saved profile (class, stream, marks, category, domicile, goals, scores).", {}),
    "update_profile": (t_update_profile, "Save profile details the student tells you (only with their consent). Use fields like marks_12, category, goals (list), scores ({exam_id:{rank|percentile|score|category_rank}}).",
                       {"fields": {"type": "object", "description": "Profile fields to update"}}),
    "check_eligibility": (t_check_eligibility, "Rules engine (plain code): which exams the student is eligible for and why, with official sources.",
                          {"exam_ids": {"type": "array", "items": {"type": "string"}, "description": "Optional exam ids, e.g. jee-main, neet-ug, cuet-ug, mht-cet"}}),
    "find_colleges": (t_find_colleges, "Colleges and courses that fit the profile, with chance band (safe/target/reach/unlikely) from last year's cut-offs.",
                      {"goal": {"type": "string"}, "max_fee_lakh": {"type": "number"}, "limit": {"type": "integer"}}),
    "route_plan": (t_route_plan, "Build the student's two-year route plan: eligible exams, dated events, milestones.", {}),
    "get_calendar": (t_get_calendar, "Dates for exams with official links and whether each date is confirmed or only expected.",
                     {"exam_ids": {"type": "array", "items": {"type": "string"}}, "upcoming_only": {"type": "boolean"}}),
    "add_exam": (t_add_exam, "Add an exam to the student's list; schedules WhatsApp reminders 7 days, 2 days and on the day.",
                 {"exam_id": {"type": "string"}}),
    "set_reminder": (t_set_reminder, "Schedule a custom WhatsApp reminder.",
                     {"text": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}, "time": {"type": "string", "description": "HH:MM, IST"}}),
    "document_checklist": (t_document_checklist, "The student's document checklist: what's uploaded, missing, or has problems (name mismatch, expiry).", {}),
    "get_form_guide": (t_get_form_guide, "Step-by-step guide to fill an exam's online application form, the fields in each step, which steps the student must do personally, and common mistakes.",
                       {"exam_id": {"type": "string"}}),
    "prepare_autofill": (t_prepare_autofill, "Prepare the profile values the Kite Chrome extension will pre-fill on a portal while the student watches. Never submits.",
                         {"portal_id": {"type": "string"}}),
    "model_counselling": (t_model_counselling, "Build and explain a counselling choice list from past opening/closing ranks and simulate rounds (freeze/float/slide). Routes: JoSAA, MCC, CSAS, MHT-CET CAP, CLAT.",
                          {"route": {"type": "string"}, "preferences": {"type": "object", "description": "{cities:[...], branches:[...], max_fee:number}"}, "simulate": {"type": "boolean"}}),
    "search_notices": (t_search_notices, "Search official notices and information bulletins; returns quotes and links to cite.",
                       {"query": {"type": "string"}, "exam_id": {"type": "string"}}),
    "find_scholarships": (t_find_scholarships, "Scholarships the student may qualify for, with deadlines and official links.", {}),
    "list_applications": (t_list_applications, "Application tracker: every application, status and next deadline.", {}),
    "update_application": (t_update_application, "Update an application's status (planned, form_started, submitted, admit_card, appeared, result, offer, accepted, rejected, joined), number, deadline or notes.",
                           {"target": {"type": "string"}, "status": {"type": "string"}, "application_no": {"type": "string"},
                            "next_deadline": {"type": "string"}, "notes": {"type": "string"}, "fee_paid": {"type": "integer"}}),
    "explore_options": (t_explore_options, "All paths after Class 12 open to a stream, ranked by the student's interests.", {"stream": {"type": "string"}}),
    "shortlist": (t_shortlist, "Add a path (from explore_options) to the student's shortlist.", {"path_id": {"type": "string"}}),
    "study_plan": (t_study_plan, "Build a week-by-week study plan for an exam.", {"exam_id": {"type": "string"}, "hours_per_day": {"type": "number"}}),
    "log_mock": (t_log_mock, "Log a mock test score.", {"exam_id": {"type": "string"}, "score": {"type": "number"}, "max_score": {"type": "number"}}),
    "hand_to_expert": (t_hand_to_expert, "Pass the conversation to a human Kite counsellor (hard cases, money decisions, counselling list review).",
                       {"reason": {"type": "string"}, "summary": {"type": "string"}, "choice_list_id": {"type": "integer"}}),
}

REQUIRED = {"update_profile": ["fields"], "add_exam": ["exam_id"], "set_reminder": ["text", "date"], "get_form_guide": ["exam_id"],
            "prepare_autofill": ["portal_id"], "model_counselling": ["route"], "search_notices": ["query"],
            "update_application": ["target"], "shortlist": ["path_id"], "study_plan": ["exam_id"], "log_mock": ["exam_id", "score", "max_score"], "hand_to_expert": ["reason", "summary"]}

PROFILE_FREE = {"search_notices", "get_calendar", "get_form_guide"}  # usable before parental consent


def schemas(names):
    out = []
    for n in names:
        fn, desc, props = REGISTRY[n]
        out.append({"name": n, "description": desc,
                    "input_schema": {"type": "object", "properties": props, "required": REQUIRED.get(n, [])}})
    return out


def run(name, sid, args):
    if name not in REGISTRY:
        return {"error": f"unknown tool {name}"}
    missing = [r for r in REQUIRED.get(name, []) if r not in (args or {})]
    if missing:
        return {"error": f"missing required input(s): {', '.join(missing)}"}
    try:
        return REGISTRY[name][0](sid, **(args or {}))
    except Exception as e:  # noqa: BLE001 - surfaced to the model as a tool error
        return {"error": f"{type(e).__name__}: {e}"}
