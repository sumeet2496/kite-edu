"""Exam preparation companion: syllabus map, a week-by-week study plan fitted to the
days left, mock-test tracking with weak-area detection, and free official resources.
Syllabus outlines follow the NCERT-based official syllabi; the official bulletin is the
final word on what's in an exam."""
import datetime as dt
import json
import math

from . import db

NCERT = "https://ncert.nic.in/textbook.php"
RESOURCES = {
    "common": [("NCERT textbooks (free)", NCERT),
               ("SATHEE — free JEE/NEET/CUET prep by the Ministry of Education and IIT Kanpur", "https://sathee.prutor.ai"),
               ("NTA mock tests and previous papers", "https://nta.ac.in")],
    "jee-main": [("JEE Main official syllabus and past papers", "https://jeemain.nta.nic.in")],
    "jee-advanced": [("JEE Advanced past papers and syllabus", "https://jeeadv.ac.in")],
    "neet-ug": [("NEET UG syllabus (NMC) and information bulletin", "https://neet.nta.nic.in")],
    "cuet-ug": [("CUET UG subject-wise syllabus", "https://cuet.nta.nic.in")],
    "mht-cet": [("MHT-CET syllabus and mock tests", "https://cetcell.mahacet.org")],
    "clat": [("CLAT sample papers and preparation material", "https://consortiumofnlus.ac.in")],
    "nda": [("UPSC NDA previous papers", "https://upsc.gov.in")],
    "ca-foundation": [("ICAI study material (free on BoS portal)", "https://www.icai.org")],
}

PHY = ["Units, measurement & kinematics", "Laws of motion", "Work, energy & power", "Rotational motion", "Gravitation",
       "Properties of solids & liquids", "Thermodynamics & kinetic theory", "Oscillations & waves", "Electrostatics",
       "Current electricity", "Magnetic effects & magnetism", "EM induction & AC", "EM waves & optics", "Dual nature & atoms/nuclei",
       "Semiconductors & experimental skills"]
CHEM = ["Basic concepts & mole concept", "Atomic structure", "Chemical bonding", "Thermodynamics (chem)", "Equilibrium",
        "Redox & electrochemistry", "Chemical kinetics", "Solutions", "Periodicity & p/d/f-block", "Coordination compounds",
        "General organic chemistry", "Hydrocarbons", "Haloalkanes, alcohols, phenols, ethers", "Aldehydes, ketones, acids, amines",
        "Biomolecules & practical chemistry"]
MATH = ["Sets, relations & functions", "Complex numbers & quadratics", "Matrices & determinants", "Permutations & combinations",
        "Binomial theorem & sequences", "Limits, continuity & differentiability", "Applications of derivatives", "Integrals",
        "Differential equations", "Coordinate geometry (straight lines, circles, conics)", "3D geometry & vectors",
        "Statistics & probability", "Trigonometry"]
BIOL = ["Diversity of living world", "Structural organisation (plants & animals)", "Cell structure & function", "Plant physiology",
        "Human physiology — digestion, breathing, circulation", "Human physiology — excretion, locomotion, neural, endocrine",
        "Reproduction", "Genetics & evolution", "Molecular basis of inheritance", "Biology & human welfare", "Biotechnology",
        "Ecology & environment"]

SYLLABUS = {
    "jee-main": {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH},
    "jee-advanced": {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH},
    "bitsat": {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH,
               "English & Logical reasoning": ["Grammar & vocabulary", "Reading comprehension", "Verbal & non-verbal reasoning"]},
    "mht-cet": {"Physics": PHY, "Chemistry": CHEM, "Mathematics": MATH},
    "neet-ug": {"Physics": PHY, "Chemistry": CHEM, "Biology": BIOL},
    "cuet-ug": {"Language (e.g. English)": ["Reading comprehension", "Vocabulary & grammar", "Verbal ability"],
                "Domain subjects (your Class 12 subjects)": ["Revise each Class 12 NCERT textbook chapter-wise"],
                "General Test": ["General knowledge & current affairs", "Numerical ability", "Logical & analytical reasoning"]},
    "clat": {"English": ["Reading comprehension passages", "Inference & vocabulary"], "Current affairs & GK": ["Last 12 months news", "Static GK basics"],
             "Legal reasoning": ["Principles & facts questions", "Constitution & torts basics"], "Logical reasoning": ["Arguments, assumptions, inferences"],
             "Quantitative techniques": ["Class 10 maths: ratios, percentages, data interpretation"]},
    "ailet": {"English": ["Reading comprehension"], "Current affairs & GK": ["Current affairs"], "Logical reasoning": ["Critical & analytical reasoning"]},
    "ipmat-indore": {"Quantitative ability": ["Arithmetic", "Algebra", "Geometry & mensuration", "Number systems", "Probability & P&C"],
                     "Verbal ability": ["Reading comprehension", "Grammar", "Vocabulary", "Para-jumbles"]},
    "nda": {"Mathematics": MATH, "General Ability (English + GK)": ["English grammar & comprehension", "Physics & chemistry basics",
                                                                    "History, geography, polity", "Current events"]},
    "uceed": {"Design aptitude": ["Visualisation & spatial reasoning", "Observation & design sensitivity", "Environmental & social awareness",
                                  "Analytical reasoning", "Drawing (Part B)"]},
    "nid-dat": {"Design aptitude": ["Drawing & sketching", "Creativity & visual thinking", "General awareness", "Studio test (mains)"]},
    "nift": {"Creative ability (CAT)": ["Drawing, colour, composition"], "General ability (GAT)": ["Quant", "Communication & English", "Analytical ability", "GK"]},
    "nata": {"Drawing & aptitude": ["Visual reasoning", "Logical derivation", "Sets & relations", "Drawing & composition"]},
    "nchm-jee": {"Aptitude": ["Numerical ability", "Reasoning", "English", "General knowledge", "Aptitude for service sector"]},
    "ca-foundation": {"Accounting": ["Accounting principles & process", "Final accounts", "Partnership"], "Business laws": ["Contract Act", "Sale of Goods", "Partnership & LLP"],
                      "Quantitative aptitude": ["Maths, logical reasoning, statistics"], "Business economics": ["Micro & macro basics"]},
}


def _load_more():
    """Syllabus outlines for every other exam Kite tracks (kite/syllabi.py)."""
    from . import syllabi
    for k, v in syllabi.EXTRA.items():
        SYLLABUS.setdefault(k, v)
    for k, v in syllabi.RESOURCES.items():
        RESOURCES.setdefault(k, v)
    return syllabi.NOTES


NOTES = None


def syllabus(exam_id):
    global NOTES
    NOTES = NOTES if NOTES is not None else _load_more()
    s = SYLLABUS.get(exam_id)
    if not s:
        return None
    return {"exam_id": exam_id, "subjects": s, "resources": RESOURCES["common"] + RESOURCES.get(exam_id, []),
            "note": NOTES.get(exam_id, "") + (" " if NOTES.get(exam_id) else "")
            + "Outline based on the official syllabus. Check the year's information bulletin for exact topics and weightage."}


def next_exam_date(exam_id):
    r = db.q1("SELECT MIN(date) AS d FROM exam_events WHERE exam_id=? AND kind='exam' AND date>=?", (exam_id, dt.date.today().isoformat()))
    return r["d"] if r and r["d"] else None


def merged_syllabus(exam_ids):
    """One syllabus for several exams: each subject once, topics merged without repeats, and which exams need it."""
    syl, need = {}, {}
    names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
    for e in exam_ids:
        for subj, topics in (SYLLABUS.get(e) or {}).items():
            cur = syl.setdefault(subj, [])
            for t in topics:
                if t not in cur:
                    cur.append(t)
            need.setdefault(subj, []).append(names.get(e, e))
    return syl, need


def build_combined(student_id, exam_ids, hours_per_day=4, strong=None, weak=None, carry_progress=False):
    """ONE plan for all the student's exams (that's how students actually study): shared subjects once,
    exam-specific parts (e.g. CLAT legal reasoning) added, timed to the earliest exam."""
    exam_ids = [e for e in exam_ids if e in SYLLABUS]
    if not exam_ids:
        raise ValueError("None of your exams has a syllabus outline yet")
    if len(exam_ids) == 1:
        return build_plan(student_id, exam_ids[0], None, hours_per_day, strong, weak, carry_progress=carry_progress)
    syl, need = merged_syllabus(exam_ids)
    dates = sorted(d for d in (next_exam_date(e) for e in exam_ids) if d)
    return build_plan(student_id, "combined", dates[0] if dates else None, hours_per_day, strong, weak, syl=syl,
                      extra={"exams": exam_ids, "subject_exams": need}, carry_progress=carry_progress)


def build_plan(student_id, exam_id, exam_date=None, hours_per_day=4, strong=None, weak=None, syl=None, extra=None, carry_progress=False):
    """Week-by-week plan: ~65% learning, ~20% revision, last ~15% full mocks + analysis.
    Weak subjects/topics get more time; strong ones less."""
    syl = syl or SYLLABUS.get(exam_id)
    if not syl:
        raise ValueError(f"No syllabus outline for {exam_id} yet")
    old = current_plan(student_id) if carry_progress else None
    today = dt.date.today()
    exam_date = exam_date or (next_exam_date(exam_id) if exam_id != "combined" else None) or (today + dt.timedelta(days=120)).isoformat()
    days = max(14, (dt.date.fromisoformat(exam_date) - today).days)
    weeks = max(2, days // 7)
    learn_w = max(1, round(weeks * 0.65))
    rev_w = max(1, round(weeks * 0.2))
    mock_w = max(1, weeks - learn_w - rev_w)
    weak = [w.lower() for w in (weak or [])]
    strong = [x.lower() for x in (strong or [])]
    topics = []
    # interleave subjects (one topic from each in turn) so every week covers all subjects
    longest = max(len(ts) for ts in syl.values())
    order = [(subj, ts[i]) for i in range(longest) for subj, ts in syl.items() if i < len(ts)]
    for subj, t in order:
        if True:
            w = 1.0
            if any(k in subj.lower() or k in t.lower() for k in weak):
                w = 1.6
            if any(k in subj.lower() or k in t.lower() for k in strong):
                w = 0.6
            topics.append((subj, t, w))
    total_w = sum(t[2] for t in topics)
    per_week = total_w / learn_w
    plan, wk, acc, cur = [], 1, 0.0, []
    for subj, t, w in topics:
        cur.append({"subject": subj, "topic": t, "hours": round(w / total_w * learn_w * 7 * hours_per_day * 0.8, 1)})
        acc += w
        if acc >= per_week * wk and wk < learn_w:
            plan.append({"week": wk, "phase": "Learn", "topics": cur, "mock": wk % 2 == 0})
            cur, wk = [], wk + 1
    if cur:
        plan.append({"week": wk, "phase": "Learn", "topics": cur, "mock": True})
        wk += 1
    for i in range(rev_w):
        plan.append({"week": wk, "phase": "Revise", "topics": [{"subject": s, "topic": f"Revise all {s} — formulas, NCERT, mistakes notebook", "hours": None}
                                                               for s in syl], "mock": True})
        wk += 1
    for i in range(mock_w):
        plan.append({"week": wk, "phase": "Mock tests", "topics": [{"subject": "All", "topic": "2–3 full-length timed mocks + analysis of every mistake", "hours": None}], "mock": True})
        wk += 1
    start = today
    for p in plan:
        p["starts"] = (start + dt.timedelta(weeks=p["week"] - 1)).isoformat()
    daily = {"hours_per_day": hours_per_day,
             "routine": ["New topic (theory + NCERT) — 40%", "Practice questions — 40%", "Revision of last week + mistakes notebook — 20%"],
             "weekly": "One timed mock or sectional test every 1–2 weeks; analyse every wrong answer before moving on."}
    data = {"exam_id": exam_id, "exam_date": exam_date, "weeks": len(plan), "days_left": days, "daily": daily, "plan": plan,
            "resources": RESOURCES["common"] + [r for e in ((extra or {}).get("exams") or [exam_id]) for r in RESOURCES.get(e, [])],
            "weak": weak or [], **(extra or {})}
    progress = {}
    if old:  # a rebalanced plan keeps the topics already ticked off
        topics_now = {t["topic"] for w in plan for t in w["topics"]}
        progress = {k: v for k, v in (old.get("progress") or {}).items() if v and k in topics_now}
    pid = db.ex("INSERT INTO study_plans(student_id, exam_id, exam_date, hours_per_day, plan, progress) VALUES (?,?,?,?,?,?)",
                (student_id, exam_id, exam_date, hours_per_day, json.dumps(data), json.dumps(progress)))
    data["id"] = pid
    return data


def current_plan(student_id, exam_id=None):
    sql = "SELECT * FROM study_plans WHERE student_id=?" + (" AND exam_id=?" if exam_id else "") + " ORDER BY id DESC LIMIT 1"
    r = db.q1(sql, (student_id, exam_id) if exam_id else (student_id,))
    if not r:
        return None
    data = db.jload(r["plan"], {})
    data["id"] = r["id"]
    data["progress"] = db.jload(r["progress"], {})
    today = dt.date.today().isoformat()
    data["this_week"] = next((p for p in reversed(data.get("plan", [])) if p["starts"] <= today), (data.get("plan") or [None])[0])
    done = sum(1 for v in data["progress"].values() if v)
    total = sum(len(p["topics"]) for p in data.get("plan", []) if p["phase"] == "Learn")
    data["completion"] = round(done / total, 2) if total else 0
    return data


def mark_topic(student_id, plan_id, topic, done=True):
    r = db.q1("SELECT progress FROM study_plans WHERE id=? AND student_id=?", (plan_id, student_id))
    if not r:
        raise ValueError("plan not found")
    prog = db.jload(r["progress"], {})
    prog[topic] = bool(done)
    db.ex("UPDATE study_plans SET progress=? WHERE id=?", (json.dumps(prog), plan_id))
    return prog


def log_mock(student_id, exam_id, score, max_score, subject_scores=None, taken_on=None, notes=None):
    mid = db.ex("INSERT INTO mock_tests(student_id, exam_id, taken_on, score, max_score, subject_scores, notes) VALUES (?,?,?,?,?,?,?)",
                (student_id, exam_id, taken_on or dt.date.today().isoformat(), score, max_score, json.dumps(subject_scores or {}), notes))
    return {"id": mid, **mock_summary(student_id, exam_id)}


def mock_summary(student_id, exam_id=None):
    sql = "SELECT * FROM mock_tests WHERE student_id=?" + (" AND exam_id=?" if exam_id else "") + " ORDER BY taken_on, id"
    rows = db.q(sql, (student_id, exam_id) if exam_id else (student_id,))
    if not rows:
        return {"tests": [], "trend": None, "weak_subjects": []}
    pct = [round(100 * r["score"] / r["max_score"], 1) for r in rows if r["max_score"]]
    trend = None
    if len(pct) >= 2:
        recent = pct[-3:]
        trend = "improving" if recent[-1] > recent[0] + 2 else ("dropping" if recent[-1] < recent[0] - 2 else "steady")
    subj = {}
    for r in rows[-5:]:
        for k, v in (db.jload(r["subject_scores"], {}) or {}).items():
            try:
                got, out_of = (v if isinstance(v, (list, tuple)) else (v, None))
                subj.setdefault(k, []).append(100 * float(got) / float(out_of) if out_of else float(got))
            except (TypeError, ValueError):
                continue
    avg = {k: round(sum(v) / len(v), 1) for k, v in subj.items()}
    weak = sorted(avg, key=avg.get)[:2] if len(avg) >= 2 else []
    return {"tests": [{**r, "percent": round(100 * r["score"] / r["max_score"], 1) if r["max_score"] else None,
                       "subject_scores": db.jload(r["subject_scores"], {})} for r in rows],
            "trend": trend, "latest_percent": pct[-1] if pct else None, "best_percent": max(pct) if pct else None,
            "subject_average": avg, "weak_subjects": weak,
            "advice": (f"Focus the next two weeks on {', '.join(weak)}: redo NCERT examples, then 30 timed questions a day." if weak else
                       "Log subject-wise scores to see your weak areas.")}


NOTES = _load_more()  # every exam's outline is available to syllabus views and study plans
