"""Progressive profiling: instead of a long sign-up form, Kite asks one short question at a time,
in the order it actually needs the answers (eligibility first, then matching, then forms), and
explains why. Skipped questions come back after a week."""
import datetime as dt

from . import db, rules, tools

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
    ("study_hours", "How many hours a day can you give to preparation?", "Kite fits your study plan to it.", "choice",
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


def _goal_exams(s):
    goals = db.jload(s.get("goals"), []) or list(rules.GOAL_EXAMS)[:3]
    ids = []
    for g in goals:
        for e in rules.GOAL_EXAMS.get(g, [])[:8]:
            if e not in ids:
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


def pending(s):
    skipped = _prefs(s).get("skipped") or {}
    week_ago = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    out = []
    for key, q, why, typ, opts, applies, answered in QUESTIONS:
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
    total = sum(1 for q in QUESTIONS if _safe(q[5], s))
    done = sum(1 for q in QUESTIONS if _safe(q[5], s) and _safe(q[6], s))
    return {"question": p[0] if p else None, "remaining": len(p), "complete": round(100 * done / total) if total else 100}


def _safe(fn, s):
    try:
        return bool(fn(s))
    except Exception:
        return False


def answer(s, key, value):
    """Save one answer to the right place. Returns the field label for the activity feed."""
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
