"""Counselling modeller: builds and explains a choice list from past opening and
closing ranks, and simulates round-by-round allotment with freeze/float/slide advice.
It estimates, it never promises a seat."""
from . import db, rules

ROUTE_EXAMS = {"JoSAA": ["jee-main", "jee-advanced"], "MCC": ["neet-ug"], "CSAS": ["cuet-ug"],
               "MHT-CET CAP": ["mht-cet"], "CLAT": ["clat"]}


def _routes_match(course_route, route):
    return course_route == route or (route == "JoSAA" and course_route.startswith("JoSAA"))


def build_choice_list(student, route, preferences=None, max_items=25):
    """preferences: {"cities": [...], "branches": [...keywords], "max_fee": float, "avoid": [college ids]}"""
    preferences = preferences or {}
    matches = [m for m in rules.college_matches(student, limit=500) if _routes_match(m["route"], route)]
    if preferences.get("branches"):
        kws = [k.lower() for k in preferences["branches"]]
        matches = [m for m in matches if any(k in m["course"].lower() for k in kws)] or matches
    if preferences.get("max_fee") is not None:
        matches = [m for m in matches if (m["fee_lakh_per_year"] or 0) <= preferences["max_fee"]]
    cities = [c.lower() for c in preferences.get("cities", [])]

    def score(m):
        band = {"reach": 0, "target": 1, "safe": 2, "unknown": 3, "unlikely": 4}.get(m["chance"], 5)
        pref = 0 if (not cities or m["city"].lower() in cities) else 1
        return (band, pref, m["nirf_rank"] or 999)

    # Order: a few reach options first (choice order is your true preference; a higher
    # choice never hurts you), then target, then enough safe options to guarantee a seat.
    matches.sort(key=score)
    reach = [m for m in matches if m["chance"] == "reach"][:6]
    target = [m for m in matches if m["chance"] == "target"]
    safe = [m for m in matches if m["chance"] == "safe"]
    unknown = [m for m in matches if m["chance"] == "unknown"]
    items = (reach + target + safe + unknown)[:max_items]
    for i, m in enumerate(items, 1):
        m["order"] = i
        m["why"] = explain(m)
    warnings = []
    if not safe:
        warnings.append("No 'safe' option in this list. Add more options with last-year closing values comfortably beyond yours, or you may end up without a seat.")
    if any(m["data_is_sample"] for m in items):
        warnings.append("Cut-off data in this list is sample/placeholder data and must be replaced with official result files before real use.")
    return {"route": route, "items": items, "warnings": warnings,
            "rules": "Fill choices in your true order of preference. Being allotted a lower choice never blocks a higher one in later rounds if you choose Float or Slide.",
            "disclaimer": "Based on last year's cut-offs. Cut-offs change every year; this is an estimate, not a guarantee."}


def explain(m):
    if m["chance"] == "holistic":
        return "Holistic admission: no cut-off; depends on essays, interview and record."
    if m["your_value"] is None:
        return f"Add your {m['exam_id']} {m['metric']} to see your chance. Last year round 1 closed at {m['closing_round1']}, final round at {m['closing_last_round']}."
    word = "rank" if m["metric"] == "rank" else m["metric"]
    return (f"Your {word} {m['your_value']} vs last year's ({m['last_year']}) closing {word}: round 1 {m['closing_round1']}, "
            f"final round {m['closing_last_round']} → {m['chance']}.")


def _qualifies(metric, value, closing):
    if value is None or closing is None:
        return False
    return value <= closing if metric == "rank" else value >= closing


def simulate_rounds(student, items):
    """Replays last year's round-by-round closing values against the student's value
    to show where they would likely land in each round and what to choose."""
    cat = student.get("category") or "GEN"
    p = rules._profile(student)
    rounds_out = []
    max_round = 0
    per_item = []
    for it in items:
        cy, cuts = rules.last_year_cutoffs(it["course_id"], cat, home_state=(p.get("domicile_state") == it.get("state")))
        # position-based so a single published final round still simulates (round 1 = earliest published)
        per_item.append((it, {i + 1: c["closing_rank"] for i, c in enumerate(cuts)}))
        max_round = max(max_round, len(cuts))
    current = None
    for r in range(1, max_round + 1):
        allotted = None
        for it, closing in per_item:
            val = rules.student_metric(p, it["exam_id"], it["metric"])
            if _qualifies(it["metric"], val, closing.get(r)):
                allotted = it
                break
        if allotted is None:
            advice = "No seat likely this round. Stay registered; seats open up in later rounds."
        elif allotted["order"] == 1:
            advice = "Top choice reached: Freeze."
        elif current and allotted["order"] == current["order"]:
            advice = "Same seat as before. Keep Float if you still want higher choices, or Freeze to stop."
        else:
            same_inst_higher = any(i["college"] == allotted["college"] and i["order"] < allotted["order"] for i, _ in per_item)
            advice = ("Float: accept this seat and stay in line for higher choices in any institute."
                      if not same_inst_higher else
                      "Slide if you only want a better branch in this same institute; Float if you'd move institutes.")
        current = allotted or current
        rounds_out.append({"round": r, "allotted": (f"{allotted['college']} — {allotted['course']} (choice {allotted['order']})" if allotted else None),
                           "advice": advice})
    return {"category": cat, "rounds": rounds_out,
            "note": "Simulation replays last year's closing values. Actual allotment depends on this year's candidates."}


def save_choice_list(student_id, route, items):
    import json
    return db.ex("INSERT INTO choice_lists(student_id, route, items) VALUES (?,?,?)",
                 (student_id, route, json.dumps(items, default=str)))
