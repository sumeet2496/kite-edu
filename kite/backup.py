"""Plan B. When an exam is close and the student's mock scores don't reach the colleges they've saved,
Kite recommends extra routes that still fit what they enjoy:

  1. same exams, other options: colleges and branches the same exams can get them at their current level
  2. other paths: courses that match their interests, reached through different exams (or merit/own process)

Kite only recommends here; the student decides (shortlisting a path lets Autopilot build its colleges and track its exams)."""
import datetime as dt
import json

from . import calibre, catalog, db, rules

NEAR_DAYS = 120
STATE_CET = {"Maharashtra": "mht-cet", "Karnataka": "kcet", "West Bengal": "wbjee", "Telangana": "ts-eapcet", "Andhra Pradesh": "ap-eapcet",
             "Kerala": "keam", "Gujarat": "gujcet", "Odisha": "ojee", "Bihar": "bcece", "Tamil Nadu": "tnea"}


def _next_exam(sid):
    r = db.q1("""SELECT ev.date d, e.name FROM exam_events ev JOIN exams e ON e.id=ev.exam_id JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                 WHERE ev.kind='exam' AND ev.date >= ? ORDER BY ev.date LIMIT 1""", (sid, dt.date.today().isoformat()))
    return (r["name"], (dt.date.fromisoformat(r["d"]) - dt.date.today()).days) if r else (None, None)


def _fmt_num(val, metric):
    if val is None:
        return "–"
    if metric == "percentile":
        return f"{float(val):.2f} %ile"
    if metric == "rank":
        return f"~{int(round(val)):,} rank"
    return f"{val:g}"


def college_fit_check(s):
    """Check saved colleges against the student's current mock / diagnostic / real scores,
    flag difficult ones with a clear alert, and suggest reachable alternatives."""
    sid = s["id"]
    cal = calibre.summary(s)
    if not cal["has_signal"]:
        return {"has_level": False, "alert": False, "difficult": [], "alternatives": [], "in_reach": 0, "total_saved": 0}
    rows = db.q("""SELECT sc.course_id, sc.bucket, sc.added_by, sc.note, c.name AS course, c.exam_id, c.route, c.metric, c.goal,
                          co.name AS college, co.city, co.state, co.nirf_rank
                   FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id JOIN colleges co ON co.id=c.college_id
                   WHERE sc.student_id=? ORDER BY sc.added_at""", (sid,))
    if not rows:
        return {"has_level": True, "alert": False, "difficult": [], "alternatives": [], "in_reach": 0, "total_saved": 0}

    goals = sorted(set(rules.student_goals(s)) | {r["goal"] for r in rows if r["goal"]})
    s2 = dict(s, goals=json.dumps(goals)) if goals else s
    all_matches = rules.college_matches(s2, limit=None, include_unrated=True)
    by_cid = {m["course_id"]: m for m in all_matches}
    exam_rows = db.q("SELECT id, name, official_url FROM exams")
    names = {e["id"]: e["name"] for e in exam_rows}
    exam_urls = {e["id"]: e["official_url"] for e in exam_rows if e["official_url"]}
    mocks = {}
    for r in db.q("SELECT exam_id, score, max_score, taken_on FROM mock_tests WHERE student_id=? ORDER BY taken_on DESC, id DESC", (sid,)):
        mocks.setdefault(r["exam_id"], r)

    saved_ids = {r["course_id"] for r in rows}
    unlikely_rows, reach_rows, in_reach = [], [], 0
    for r in rows:
        m = by_cid.get(r["course_id"]) or {}
        ch = m.get("chance")
        if ch in ("safe", "target"):
            in_reach += 1
        elif ch in ("unlikely", "reach"):
            ex_id = r["exam_id"]
            ex_name = names.get(ex_id, ex_id or r["route"])
            mk = mocks.get(ex_id)
            parts = []
            if mk:
                parts.append(f"mock {mk['score']:g}/{mk['max_score']:g}")
            if m.get("your_value") is not None:
                parts.append(_fmt_num(m["your_value"], r["metric"]))
            lvl_txt = ", ".join(parts) or "current level"
            cut_txt = _fmt_num(m.get("closing_last_round"), r["metric"]).lstrip("~")
            if ch == "unlikely":
                reason = (f"Your {ex_name} score ({lvl_txt}) makes this difficult right now — last year closed at "
                          f"{cut_txt} ({m.get('last_year')}). Consider other options below or keep it as a dream reach.")
            else:
                reason = (f"Your {ex_name} score ({lvl_txt}) is slightly behind last year's closing "
                          f"{cut_txt} ({m.get('last_year')}). Add safer options alongside it.")
            item = {
                "course_id": r["course_id"], "college": r["college"], "course": r["course"], "city": r["city"],
                "state": r["state"], "bucket": r["bucket"], "exam_id": ex_id, "exam_name": ex_name,
                "metric": r["metric"], "chance": ch, "your_value": m.get("your_value"),
                "closing_last_round": m.get("closing_last_round"), "last_year": m.get("last_year"),
                "mock_score": f"{mk['score']:g}/{mk['max_score']:g}" if mk else None, "reason": reason,
            }
            (unlikely_rows if ch == "unlikely" else reach_rows).append(item)

    difficult = unlikely_rows if unlikely_rows else (reach_rows if in_reach == 0 else [])
    alert = bool(difficult)

    score_bits = []
    for est in (cal.get("estimates") or []):
        if not est.get("basis"):
            continue
        eid = est["exam_id"]
        mk = mocks.get(eid)
        ex_n = est.get("label") or names.get(eid, eid)
        src = est.get("result") if est.get("basis") == "result" else (est.get("mid") or {})
        val_txt = f"{src['percentile']:.1f} %ile" if src.get("percentile") is not None else (
            f"~{int(round(src['rank'])):,} rank" if src.get("rank") is not None else "")
        if mk and val_txt:
            score_bits.append(f"{ex_n}: {mk['score']:g}/{mk['max_score']:g} ({val_txt})")
        elif mk:
            score_bits.append(f"{ex_n}: {mk['score']:g}/{mk['max_score']:g}")
        elif val_txt:
            score_bits.append(f"{ex_n}: {val_txt}")
        if len(score_bits) >= 3:
            break
    if not score_bits and mocks:
        for eid, mk in list(mocks.items())[:2]:
            score_bits.append(f"{names.get(eid, eid)}: {mk['score']:g}/{mk['max_score']:g}")
    score_summary = " · ".join(score_bits)

    prefs = db.jload(s.get("prefs"), {}) or {}
    removed = set(prefs.get("removed_colleges") or [])
    branches = prefs.get("branches") or []
    saved_exams = {r["exam_id"] for r in rows if r["exam_id"]} | {r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,))}
    from .features import branch_match
    cands = [m for m in all_matches if m["chance"] in ("safe", "target") and m["closing_last_round"] is not None
             and m["course_id"] not in saved_ids and m["course_id"] not in removed]
    cands.sort(key=lambda m: (
        m["exam_id"] not in saved_exams,
        not (branches and branch_match(m["course"], branches)),
        not m["preferred"],
        m["chance"] != "target",
        m["nirf_rank"] or 9999,
    ))
    seen_col, alts = set(), []
    for m in cands:
        if m["college"] in seen_col:
            continue
        seen_col.add(m["college"])
        alts.append({
            "course_id": m["course_id"], "college": m["college"], "course": m["course"], "city": m["city"],
            "state": m["state"], "chance": m["chance"], "closing_last_round": m["closing_last_round"],
            "last_year": m["last_year"], "metric": m["metric"], "exam_id": m["exam_id"],
            "exam_name": names.get(m["exam_id"], m["exam_id"] or m["route"]), "nirf_rank": m["nirf_rank"],
        })
        if len(alts) >= 12:
            break

    headline = (f"At your current score{f' ({score_summary})' if score_summary else ''}, {len(difficult)} college(s) on your list "
                f"look difficult. Consider safer options that fit your score — you can keep your dream picks or swap any time.") if alert else ""
    return {
        "has_level": True, "alert": alert, "headline": headline, "score_summary": score_summary,
        "difficult": difficult, "alternatives": alts, "in_reach": in_reach, "total_saved": len(rows),
    }


def plan_b(s, requested=False):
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
           "added_by_kite": len(planb_added), "fit_check": college_fit_check(s), "requested": bool(requested)}
    if not trigger and not requested:
        return res
    res["reason"] = ((f"{exam_name} is {days} days away, and at your latest mock level {out_of_reach} of your {len(saved)} saved colleges "
                      f"are out of reach. Keep going, and add a safety net that still fits what you enjoy.")
                     if trigger else "Here are additional routes to consider. Check each official source and choose what suits you.")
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
        same_rows.append({k: m[k] for k in ("course_id", "college", "course", "city", "state", "chance", "closing_last_round", "last_year", "metric", "exam_id")}
                         | {"cutoff_source": m.get("cutoff_source")})
        if len(same_rows) >= 6:
            break
    res["same_exams"] = same_rows
    # 2. other paths: courses matching their interests, through exams they aren't taking yet (or merit / own process)
    elig = {r["exam_id"]: r for r in rules.check_eligibility(s)["results"]}
    exam_rows = db.q("SELECT id, name, official_url FROM exams")
    names = {e["id"]: e["name"] for e in exam_rows}
    exam_urls = {e["id"]: e["official_url"] for e in exam_rows if e["official_url"]}
    paths = []
    for p in catalog.options_for(s.get("stream"), list(interests), goals):
        if p["id"] in shortlist:
            continue
        path_exams = [e for e in p["exams"] if e not in catalog.EXCLUDED_EXAMS]
        common = [t for t in p["tags"] if t in interests]
        if not common and p.get("match", 0) <= 0:
            continue  # must fit what the student enjoys or chose
        new_exams = [e for e in path_exams if e not in tracked and elig.get(e, {}).get("status") not in (None, "not_eligible")]
        if path_exams and not new_exams and all(e in tracked for e in path_exams):
            continue  # nothing new: it's covered by "same exams"
        colleges = db.q(f"""SELECT co.name college, c.name course, c.metric FROM courses c JOIN colleges co ON co.id=c.college_id
                            WHERE c.exam_id IN ({",".join("?" * max(1, len(path_exams)))}) ORDER BY co.nirf_rank IS NULL, co.nirf_rank LIMIT 3""",
                        path_exams or ["-"])
        paths.append({"id": p["id"], "name": p["name"], "field": p["field"], "duration": p["duration"], "careers": p["careers"][:3],
                      "exams": [names.get(e, e) for e in new_exams[:3]], "no_exam": not path_exams,
                      "exam_sources": [{"name": names.get(e, e), "url": exam_urls[e]} for e in new_exams[:3] if e in exam_urls],
                      "because": [catalog.INTEREST_LABELS.get(t, t) for t in common[:2]], "colleges": [c["college"] for c in colleges]})
        if len(paths) >= 4:
            break
    if requested and not paths:
        for p in catalog.options_for(s.get("stream"), list(interests), goals):
            if p["id"] in shortlist:
                continue
            path_exams = [e for e in p["exams"] if e not in catalog.EXCLUDED_EXAMS]
            available_exams = [e for e in path_exams if elig.get(e, {}).get("status") not in (None, "not_eligible")]
            paths.append({"id": p["id"], "name": p["name"], "field": p["field"], "duration": p["duration"],
                          "careers": p["careers"][:3], "exams": [names.get(e, e) for e in available_exams[:3]],
                          "no_exam": not path_exams, "exam_sources": [{"name": names.get(e, e), "url": exam_urls[e]}
                                                                        for e in available_exams[:3] if e in exam_urls],
                          "because": [], "colleges": []})
            if len(paths) >= 4:
                break
    # the home-state engineering exam is the classic backup for engineering aspirants
    cet = STATE_CET.get(s.get("domicile_state") or "")
    if "engineering" in goals and cet and cet not in tracked and elig.get(cet, {}).get("status") not in (None, "not_eligible"):
        res["home_exam"] = {"id": cet, "name": names.get(cet, cet),
                            "why": f"Home-state seats in {s.get('domicile_state')} usually close at easier ranks than all-India ones"}
    res["other_paths"] = paths
    return res
