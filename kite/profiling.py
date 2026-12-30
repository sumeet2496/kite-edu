"""Progressive profiling: instead of a long sign-up form, Kite asks one short question at a time,
in the order it actually needs the answers (eligibility first, then matching, then forms), and
explains why. Skipped questions come back after a week."""
import datetime as dt

from . import catalog, db, rules, tools

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand",
          "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan",
          "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
          "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"]


def _prefs(s):
    return db.jload(s.get("prefs"), {}) or {}


def _cl(s):
    return s.get("class_level") or 12


# key, question, why, type, options (list of [value, label] or callable), applies(s), answered(s)
QUESTIONS = [
    ("domicile_state", "Which state are you from (your domicile)?", "Most colleges keep seats for home-state students.", "select",
     [[x, x] for x in STATES], lambda s: True, lambda s: s.get("domicile_state")),
    ("category", "Which category do you belong to?",  # not asked here (sensitive): set on Forms -> form details "Reserved seats, fee waivers and lower cut-offs depend on it.", "choice",
     [["GEN", "General"], ["EWS", "EWS"], ["OBC-NCL", "OBC (non-creamy)"], ["SC", "SC"], ["ST", "ST"]], lambda s: True,
     lambda s: (s.get("category") or "GEN") != "GEN" or "category" in (_prefs(s).get("asked") or [])),  # the column defaults to GEN
    ("dob", "What's your date of birth?", "Exams have age limits, and every form asks for it exactly as on your Class 10 certificate.", "date",
     None, lambda s: True, lambda s: s.get("dob")),
    ("favourite_subjects", "Which subjects do you like most?", "Kite uses them to suggest the stream that fits you.", "multi",
     [[x, x] for x in ["Maths", "Science", "Biology", "Computers", "Social Science", "Languages", "Art", "Business", "Sports"]],
     lambda s: _cl(s) <= 10, lambda s: _prefs(s).get("background", {}).get("favourite_subjects")),
    ("maths_feel", "How does maths feel to you?", "Some streams are maths-heavy; Kite will warn you where it matters.", "choice",
     [["easy", "I enjoy it"], ["ok", "It's okay"], ["hard", "It's hard for me"]],
     lambda s: _cl(s) <= 10, lambda s: _prefs(s).get("background", {}).get("maths_feel")),
    ("marks_10", "What did you score in Class 10 (or your latest exam)?", "Needed for eligibility and some scholarships. An estimate is fine.", "number",
     None, lambda s: True, lambda s: s.get("marks_10") is not None),
    ("exams", "Which entrance exams are you taking or planning?", "Kite tracks their dates and reminds you before every deadline.", "multi",
     "exams", lambda s: _cl(s) >= 11 and bool(_goal_exams(s)), lambda s: bool(db.q1("SELECT 1 FROM student_exams WHERE student_id=?", (s["id"],))) or _prefs(s).get("no_exams")),
    ("marks_12", "What do you expect (or got) in Class 12, in %?", "Many colleges need a minimum % (for example 75% for IITs/NITs).", "number",
     None, lambda s: _cl(s) >= 12, lambda s: s.get("marks_12") is not None),
    ("gender", "How do you identify?", "Some seats and fee waivers are for girls; forms ask for it.", "choice",
     [["F", "Female"], ["M", "Male"], ["T", "Transgender"], ["O", "Prefer not to say"]], lambda s: True, lambda s: s.get("gender")),
    ("study_hours", "How many hours a day can you give to preparation?", "Kite uses this for your preparation preferences.", "choice",
     [["2", "Up to 2"], ["4", "3–4"], ["6", "5–6"], ["8", "7+"]], lambda s: _cl(s) >= 11, lambda s: _prefs(s).get("study_hours")),
    ("branches", "Which engineering branches would you like?", "Autopilot builds your college list from them.", "multi",
     "branches", lambda s: "engineering" in (db.jload(s.get("goals"), []) or []), lambda s: _prefs(s).get("branches")),
    ("where", "Where would you study?", "Kite puts colleges you'd actually choose first.", "choice",
     [["home", "Only my home state"], ["nearby", "Home or nearby states"], ["anywhere", "Anywhere in India"], ["abroad", "India or abroad"]],
     lambda s: _cl(s) >= 11, lambda s: _prefs(s).get("where")),
    ("budget_lakh", "What can your family spend on fees each year?", "So Kite can flag colleges over budget and find aid.", "choice",
     [["1", "Under ₹1 lakh"], ["2.5", "Up to ₹2.5 lakh"], ["5", "Up to ₹5 lakh"], ["10", "Up to ₹10 lakh"], ["50", "No limit"]],
     lambda s: _cl(s) >= 11, lambda s: s.get("budget_lakh") is not None),
    ("income_lakh", "Roughly, what is your family's yearly income?", "Only used to find scholarships and fee waivers you qualify for.", "choice",
     [["1", "Under ₹1 lakh"], ["2.5", "₹1–2.5 lakh"], ["5", "₹2.5–5 lakh"], ["8", "₹5–8 lakh"], ["12", "₹8–12 lakh"], ["20", "Above ₹12 lakh"]],
     lambda s: True, lambda s: s.get("income_lakh") is not None),
    ("pwd", "Do you have a disability (PwD)?", "PwD candidates get reserved seats and relaxations.", "choice",
     [["0", "No"], ["1", "Yes"]], lambda s: True, lambda s: s.get("pwd") is not None and "pwd" in (_prefs(s).get("asked") or [])),
    ("board", "Which board are you studying in?", "Board rules decide some eligibility and marks conversions.", "choice",
     [[x, x] for x in ["CBSE", "ICSE/ISC", "Maharashtra State Board", "Other state board", "IB/Cambridge", "NIOS"]], lambda s: True, lambda s: s.get("board")),
    ("phone", "Want deadline reminders on WhatsApp? Your number:", "Kite messages only for your own dates. Reply STOP any time.", "tel",
     None, lambda s: True, lambda s: s.get("phone")),
    ("city", "Which city or town do you live in?", "Helps with nearby colleges and exam centres.", "text", None, lambda s: True, lambda s: s.get("city")),
    ("first_gen", "Will you be the first in your family to go to college?", "Some scholarships and mentoring are for first-generation students.", "choice",
     [["1", "Yes"], ["0", "No"]], lambda s: True, lambda s: "first_gen" in _prefs(s).get("background", {})),
]
FORM_ONLY = {"category", "pwd"}  # sensitive: only on the form details, never asked up front
QUESTIONS = [q for q in QUESTIONS if q[0] not in FORM_ONLY]
BY_KEY = {q[0]: q for q in QUESTIONS}


STAGE_LABELS = {
    "exploring_colleges": "Exploring courses and colleges",
    "colleges_selected": "Selecting colleges",
    "studying": "Preparing for entrance exams",
    "mocks": "Taking mock exams",
    "exploring_other_courses": "Want to explore other course options",
    "revising": "Revising for exams",
    "given": "Exam given / waiting for result",
    "counselling": "Result received / counselling",
}

STAGE_QUESTIONS = {
    "exploring_colleges": [
        ("stage_college_search_progress", "Where are you in exploring colleges?", "This keeps your college search stage up to date.", "choice",
         [["starting", "Just starting to explore"], ["comparing", "Comparing options"], ["shortlisting", "Building a shortlist"], ["decided", "I know which colleges I want"]]),
        ("stage_college_priority", "What matters most in your college search?", "Kite uses this to keep your next steps relevant.", "choice",
         [["course", "The course or branch"], ["location", "Location"], ["fees", "Fees and scholarships"], ["eligibility", "Eligibility and cut-offs"]]),
    ],
    "colleges_selected": [
        ("stage_college_shortlist_status", "What is the status of your college shortlist?", "You can keep exploring or move on whenever you are ready.", "choice",
         [["exploring", "Still comparing and adding colleges"], ["ready", "My shortlist is ready"]]),
    ],
    "studying": [
        ("stage_prep_progress", "How far along are you in preparing for your entrance exams?", "This is your own estimate of preparation progress.", "choice",
         [["starting", "Just getting started"], ["quarter", "About a quarter of the way"], ["half", "About halfway"], ["mostly", "Most of the way"], ["complete", "Finished my first round of preparation"]]),
        ("stage_study_schedule", "How consistent is your current study schedule?", "Kite uses this to calibrate your preparation progress.", "choice",
         [["low", "A few days each week"], ["medium", "Most weekdays"], ["high", "Daily and consistent"]]),
        ("stage_subjects", "Which subjects or sections need the most work?", "This calibrates where to focus your attention.", "text", None),
    ],
    "mocks": [],
    "exploring_other_courses": [],
    "revising": [
        ("stage_revision_scope", "How much of the syllabus have you revised?", "This gives Kite a realistic revision-stage estimate.", "choice",
         [["quarter", "About one quarter"], ["half", "About half"], ["most", "Most of it"], ["done", "Revision is complete"]]),
        ("stage_revision_confidence", "How confident do you feel on difficult topics?", "This helps calibrate the final stage.", "choice",
         [["low", "Not confident"], ["medium", "Somewhat confident"], ["high", "Confident"]]),
    ],
    "given": [
        ("stage_exam_result", "What is your current result status?", "This calibrates progress after the exam.", "choice",
         [["waiting", "Waiting for result"], ["result", "Have my score or rank"], ["counselling", "Moving to counselling"]]),
        ("stage_next_plan", "What are you preparing for next?", "This keeps the next stage specific.", "choice",
         [["counselling", "College counselling"], ["other_exam", "Another entrance exam"], ["break", "Taking a break before the next step"]]),
    ],
    "counselling": [
        ("stage_counselling_status", "Where are you in the counselling process?", "This helps Kite show the next relevant admissions steps.", "choice",
         [["registration", "Registering for counselling"], ["choices", "Filling or editing college choices"], ["allotment", "Waiting for or reviewing allotment"]]),
        ("stage_counselling_next", "What is the next thing you need to do?", "Kite can help you keep track of the next step.", "choice",
         [["documents", "Prepare or verify documents"], ["choices", "Finalize my choice list"], ["fees", "Pay or confirm a seat"], ["unknown", "I am not sure yet"]]),
    ],
}

STAGE_BY_KEY = {q[0]: q for qs in STAGE_QUESTIONS.values() for q in qs}

STAGE_PROFILE_KEYS = {
    "exploring_colleges": {"domicile_state", "marks_10", "marks_12"},
    "colleges_selected": {"domicile_state", "dob", "marks_10", "marks_12", "board"},
    "studying": {"marks_12", "study_hours"},
    "mocks": set(),
    "exploring_other_courses": set(),
    "revising": {"study_hours"},
    "given": set(),
    "counselling": {"domicile_state", "dob", "marks_10", "marks_12", "board"},
}


def _goal_exams(s):
    goals = db.jload(s.get("goals"), []) or list(rules.GOAL_EXAMS)[:3]
    ids = []
    for g in goals:
        for e in rules.GOAL_EXAMS.get(g, [])[:8]:
            if e not in catalog.EXCLUDED_EXAMS and e not in ids:
                ids.append(e)
    return ids


def _options(s, opts):
    if opts == "exams":
        names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams")}
        return [[e, names.get(e, e)] for e in _goal_exams(s) if e in names][:14]
    if opts == "branches":
        from .features import BRANCHES
        return [[b, b] for b in BRANCHES]
    return opts


def _profile_questions(s):
    stage = _prefs(s).get("stage")
    keys = STAGE_PROFILE_KEYS.get(stage)
    if keys is None:
        return QUESTIONS
    return [q for q in QUESTIONS if q[0] in keys]


def pending(s):
    skipped = _prefs(s).get("skipped") or {}
    week_ago = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    out = []
    stage = _prefs(s).get("stage")
    stage_answers = (_prefs(s).get("stage_answers") or {})
    for key, question, why, typ, opts in STAGE_QUESTIONS.get(stage, []):
        if stage_answers.get(key) is not None:
            continue
        if skipped.get(key, "") > week_ago:
            continue
        out.append({"key": key, "question": question, "why": why, "type": typ, "options": opts or []})
    profile_questions = _profile_questions(s)
    for key, q, why, typ, opts, applies, answered in profile_questions:
        try:
            if not applies(s) or answered(s):
                continue
        except Exception:
            continue
        if skipped.get(key, "") > week_ago:
            continue
        out.append({"key": key, "question": q, "why": why, "type": typ, "options": _options(s, opts)})
    return out


def next_question(s):
    p = pending(s)
    stage = _prefs(s).get("stage")
    stage_answers = (_prefs(s).get("stage_answers") or {})
    stage_total = len(STAGE_QUESTIONS.get(stage, []))
    stage_done = sum(1 for q in STAGE_QUESTIONS.get(stage, []) if stage_answers.get(q[0]) is not None)
    profile_questions = _profile_questions(s)
    total = sum(1 for q in profile_questions if _safe(q[5], s))
    done = sum(1 for q in profile_questions if _safe(q[5], s) and _safe(q[6], s))
    total += stage_total
    done += stage_done
    return {"question": p[0] if p else None, "remaining": len(p), "complete": round(100 * done / total) if total else 100}


def _safe(fn, s):
    try:
        return bool(fn(s))
    except Exception:
        return False


def answer(s, key, value):
    """Save one answer to the right place. Returns the field label for the activity feed."""
    if key in STAGE_BY_KEY:
        if value in (None, ""):
            raise ValueError("Please choose or type an answer (or press Skip).")
        prefs = _prefs(s)
        stage_answers = dict(prefs.get("stage_answers") or {})
        stage_answers[key] = value
        tools.update_profile_fields(s["id"], {"prefs": {"stage_answers": stage_answers}})
        return STAGE_BY_KEY[key][1]
    if key not in BY_KEY:
        raise ValueError("unknown question")
    sid = s["id"]
    prefs = _prefs(s)
    if value in (None, "", []) and key != "exams":
        raise ValueError("Please choose or type an answer (or press Skip).")
    if key in ("favourite_subjects", "maths_feel", "first_gen"):
        bg = dict(prefs.get("background") or {})
        bg[key] = (value == "1") if key == "first_gen" else value
        tools.update_profile_fields(sid, {"prefs": {"background": bg}})
    elif key in ("study_hours", "where", "branches"):
        tools.update_profile_fields(sid, {"prefs": {key: float(value) if key == "study_hours" else value}})
    elif key == "exams":
        if not value:
            tools.update_profile_fields(sid, {"prefs": {"no_exams": True}})
        for e in (value or [])[:6]:
            tools.run("add_exam", sid, {"exam_id": e})
    elif key == "pwd":
        tools.update_profile_fields(sid, {"pwd": 1 if value == "1" else 0, "prefs": {"asked": sorted(set((prefs.get("asked") or []) + ["pwd"]))}})
    elif key == "phone":
        from . import whatsapp
        digits = "".join(c for c in str(value) if c.isdigit())
        if len(digits) not in (10, 12):
            raise ValueError("Enter a 10-digit mobile number.")
        db.ex("UPDATE students SET phone=?, whatsapp_opt_in=1 WHERE id=?", (whatsapp.normalise_phone(digits), sid))
    else:
        if key in ("marks_10", "marks_12"):
            value = float(value)
            if not 0 <= value <= 100:
                raise ValueError("Marks should be between 0 and 100.")
        elif key in ("budget_lakh", "income_lakh"):
            value = float(value)
        elif key == "dob":
            age = (dt.date.today() - dt.date.fromisoformat(value)).days / 365.25
            if not 10 <= age <= 30:
                raise ValueError("Please check your date of birth.")
        tools.update_profile_fields(sid, {key: value})
    s2 = tools.get_student(sid)  # remember it was answered (some columns have defaults, e.g. category = GEN)
    asked = set(_prefs(s2).get("asked") or [])
    if key not in asked:
        tools.update_profile_fields(sid, {"prefs": {"asked": sorted(asked | {key})}})
    return BY_KEY[key][1]


def skip(s, key):
    skipped = dict(_prefs(s).get("skipped") or {})
    skipped[key] = dt.date.today().isoformat()
    tools.update_profile_fields(s["id"], {"prefs": {"skipped": skipped}})
