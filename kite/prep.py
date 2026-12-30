"""Exam preparation companion: syllabus maps, mock-test tracking with weak-area
detection, and free official resources.
Syllabus outlines follow the NCERT-based official syllabi; the official bulletin is the
final word on what's in an exam."""
import datetime as dt
import json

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


def official_cutoffs(student, exam_ids, matches=None, limit=40):
    """Return sourced, non-sample cut-offs for the student's exam choices."""
    from . import calibre, rules
    exams = set(exam_ids)
    if not exams:
        return []
    if matches is None:
        matches = rules.college_matches(student, limit=None, include_unrated=True)
    match_by_course = {m["course_id"]: m for m in matches if m["exam_id"] in exams}
    marks = ",".join("?" for _ in exams)
    courses = db.q(f"""SELECT c.id, c.name, c.exam_id, c.metric, co.name AS college, co.state
                       FROM courses c JOIN colleges co ON co.id=c.college_id
                       WHERE c.exam_id IN ({marks}) AND c.metric!='holistic'
                       ORDER BY c.exam_id, co.name, c.name""", tuple(sorted(exams)))
    rows = []
    category = student.get("category") or "GEN"
    for course in courses:
        years = db.q("SELECT DISTINCT year FROM cutoffs WHERE course_id=? ORDER BY year DESC", (course["id"],))
        chosen = None
        for year_row in years:
            year, cuts = rules.last_year_cutoffs(course["id"], category, year=year_row["year"],
                                                 home_state=student.get("domicile_state") == course["state"],
                                                 female_ok=student.get("gender") == "F")
            official = [r for r in cuts if not r.get("is_sample") and r.get("source_url") and r.get("closing_rank") is not None]
            vs_general = False
            if not official and category != "GEN":
                year, cuts = rules.last_year_cutoffs(course["id"], "GEN", year=year_row["year"],
                                                     home_state=student.get("domicile_state") == course["state"],
                                                     female_ok=student.get("gender") == "F")
                official = [r for r in cuts if not r.get("is_sample") and r.get("source_url") and r.get("closing_rank") is not None]
                vs_general = bool(official)
            if official:
                chosen = (year, official)
                break
        if not chosen:
            continue
        year, cuts = chosen
        first, last = cuts[0], cuts[-1]
        comparison = match_by_course.get(course["id"])
        if comparison and comparison.get("chance") != "unknown":
            chance, comparable = comparison["chance"], comparison.get("your_value") is not None
        else:
            estimate = calibre.value_for(student, course["exam_id"], course["metric"], crl=vs_general)
            chance = rules.chance_band(course["metric"], estimate[1], last["closing_rank"], first["closing_rank"]) if estimate else "unknown"
            comparable = estimate is not None
        rows.append({
            "exam_id": course["exam_id"], "college": course["college"], "course": course["name"],
            "metric": course["metric"], "closing": last["closing_rank"], "year": year,
            "round": last["round"], "quota": last["quota"], "chance": chance,
            "comparable": comparable, "source_url": last["source_url"],
        })
        if len(rows) >= limit:
            break
    return rows[:limit]


NOTES = _load_more()  # every exam's outline is available to syllabus and preparation views
