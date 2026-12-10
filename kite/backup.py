"""Plan B. When an exam is close and the student's mock scores don't reach the colleges they've saved,
Kite recommends extra routes that still fit what they enjoy:

  1. same exams, other options: colleges and branches the same exams can get them at their current level
  2. other paths: courses that match their interests, reached through different exams (or merit/own process)

Kite only recommends here; the student decides (shortlisting a path lets Autopilot build its colleges and track its exams)."""
import datetime as dt

from . import calibre, catalog, db, rules

NEAR_DAYS = 120
STATE_CET = {"Maharashtra": "mht-cet", "Karnataka": "kcet", "West Bengal": "wbjee", "Telangana": "ts-eapcet", "Andhra Pradesh": "ap-eapcet",
             "Kerala": "keam", "Gujarat": "gujcet", "Odisha": "ojee", "Bihar": "bcece", "Tamil Nadu": "tnea"}


def _next_exam(sid):
    r = db.q1("""SELECT ev.date d, e.name FROM exam_events ev JOIN exams e ON e.id=ev.exam_id JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                 WHERE ev.kind='exam' AND ev.date >= ? ORDER BY ev.date LIMIT 1""", (sid, dt.date.today().isoformat()))
    return (r["name"], (dt.date.fromisoformat(r["d"]) - dt.date.today()).days) if r else (None, None)


def plan_b(s):
    sid = s["id"]
    exam_name, days = _next_exam(sid)
    has_level = calibre.summary(s)["has_signal"]
    rows = db.q("SELECT course_id, note FROM saved_colleges WHERE student_id=?", (sid,))
    planb_added = [r["course_id"] for r in rows if (r["note"] or "").startswith("Plan B")]
    saved = [r["course_id"] for r in rows if r["course_id"] not in planb_added]  # judge the student's own choices, not Kite's Plan B additions
    live = {m["course_id"]: m for m in rules.college_matches(s, limit=5000)} if has_level else {}
    chances = [live.get(c, {}).get("chance") for c in saved]
    ok = sum(1 for c in chances if c in ("safe", "target"))
    out_of_reach = sum(1 for c in chances if c in ("reach", "unlikely", None))
    trigger = bool(days is not None and days <= NEAR_DAYS and has_level and saved and ok < max(1, len(saved) / 3))
    res = {"trigger": trigger, "exam": exam_name, "days": days, "saved": len(saved), "in_reach": ok, "out_of_reach": out_of_reach,
           "added_by_kite": len(planb_added)}
    if not trigger:
        return res
    res["reason"] = (f"{exam_name} is {days} days away, and at your latest mock level {out_of_reach} of your {len(saved)} saved colleges "
                     f"are out of reach. Keep going, and add a safety net that still fits what you enjoy.")
    interests = set(db.jload(s.get("interests"), []) or [])
    goals = db.jload(s.get("goals"), []) or []
    tracked = {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))}
    shortlist = {r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (sid,))}
    prefs = db.jload(s.get("prefs"), {}) or {}
    branches = prefs.get("branches") or []
    # 1. same exams: colleges and branches in reach now (preferring the branches / fields they wanted)
    from .features import branch_match
    same = [m for m in live.values() if m["exam_id"] in tracked and m["chance"] in ("safe", "target") and m["course_id"] not in saved
            and m["course_id"] not in planb_added and m["course_id"] not in set(prefs.get("removed_colleges") or [])]
    same.sort(key=lambda m: (not (branches and branch_match(m["course"], branches)), not m["preferred"], m["chance"] != "target", m["nirf_rank"] or 999))
    seen, same_rows = set(), []
    for m in same:
        if m["college"] in seen:
            continue
        seen.add(m["college"])
        same_rows.append({k: m[k] for k in ("course_id", "college", "course", "city", "state", "chance", "closing_last_round", "last_year", "metric", "exam_id")})
        if len(same_rows) >= 6:
            break
    res["same_exams"] = same_rows
    # 2. other paths: courses matching their interests, through exams they aren't taking yet (or merit / own process)
    elig = {r["exam_id"]: r for r in rules.check_eligibility(s)["results"]}
    names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
    paths = []
    for p in catalog.options_for(s.get("stream"), list(interests), goals):
        if p["id"] in shortlist:
            continue
        common = [t for t in p["tags"] if t in interests]
        if not common and p.get("match", 0) <= 0:
            continue  # must fit what the student enjoys or chose
        new_exams = [e for e in p["exams"] if e not in tracked and elig.get(e, {}).get("status") not in (None, "not_eligible")]
        if p["exams"] and not new_exams and all(e in tracked for e in p["exams"]):
            continue  # nothing new: it's covered by "same exams"
        colleges = db.q(f"""SELECT co.name college, c.name course, c.metric FROM courses c JOIN colleges co ON co.id=c.college_id
                            WHERE c.exam_id IN ({",".join("?" * max(1, len(p["exams"])))}) ORDER BY co.nirf_rank IS NULL, co.nirf_rank LIMIT 3""",
                        p["exams"] or ["-"])
        paths.append({"id": p["id"], "name": p["name"], "field": p["field"], "duration": p["duration"], "careers": p["careers"][:3],
                      "exams": [names.get(e, e) for e in new_exams[:3]], "no_exam": not p["exams"],
                      "because": [catalog.INTEREST_LABELS.get(t, t) for t in common[:2]], "colleges": [c["college"] for c in colleges]})
        if len(paths) >= 4:
            break
    # the home-state engineering exam is the classic backup for engineering aspirants
    cet = STATE_CET.get(s.get("domicile_state") or "")
    if "engineering" in goals and cet and cet not in tracked and elig.get(cet, {}).get("status") not in (None, "not_eligible"):
        res["home_exam"] = {"id": cet, "name": names.get(cet, cet),
                            "why": f"Home-state seats in {s.get('domicile_state')} usually close at easier ranks than all-India ones"}
    res["other_paths"] = paths
    return res
