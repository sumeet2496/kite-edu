"""Form autofill: maps the profile onto each portal's fields (field maps built by the
data team). The Chrome extension fills these in the student's own browser while they
watch. It never submits, never fills passwords, OTPs or captchas, and Kite never stores
portal passwords."""
import datetime as dt

from . import db

NEVER_FILL = ("password", "otp", "captcha", "pin", "cvv", "card")
GENDER = {"M": "Male", "F": "Female", "T": "Transgender", "O": "Third Gender"}
CATEGORY_NTA = {"GEN": "General", "EWS": "General-EWS", "OBC-NCL": "OBC-NCL", "SC": "SC", "ST": "ST"}


def transform(value, how):
    if value in (None, ""):
        return None
    if how == "upper":
        return str(value).upper()
    if how == "dd/mm/yyyy":
        try:
            return dt.date.fromisoformat(value).strftime("%d/%m/%Y")
        except ValueError:
            return value
    if how == "gender_word":
        return GENDER.get(value, value)
    if how == "category_nta":
        return CATEGORY_NTA.get(value, value)
    if how == "last10":
        return str(value)[-10:]
    return value


def prepare(student, portal_id):
    fm = db.q1("SELECT * FROM portal_field_maps WHERE portal_id=?", (portal_id,))
    if not fm:
        return {"error": f"No field map for {portal_id} yet. The data team builds one before each form opens."}
    if student.get("consent_status") != "granted":
        return {"error": "Parent consent is pending; autofill is available after consent."}
    fields, missing = [], []
    for f in db.jload(fm["fields"], []):
        if any(w in (f.get("label", "") + f.get("selector", "")).lower() for w in NEVER_FILL):
            continue
        v = transform(student.get(f["profile_field"]), f.get("transform"))
        if v is None:
            missing.append(f["label"])
        fields.append({**f, "value": v})
    return {"portal_id": portal_id, "portal": fm["name"], "host": fm["url_pattern"], "fields": fields,
            "missing_in_profile": missing,
            "rules": "Fills in your own browser while you watch. You enter OTPs, solve captchas, pay fees and accept declarations yourself. Check every field before submitting."}


# ---------------- universal form filler ----------------
# Works on any application page: the extension matches each field by its label / name / placeholder,
# so it doesn't depend on a hand-built map for every portal. Values come from the profile plus the
# "form details" students fill once in Kite (stored in prefs.form).

FORM_DETAILS = [  # key, label, placeholder (all optional, asked once, reused on every form)
    ("father_name", "Father's name", "As on your Class 10 certificate"),
    ("mother_name", "Mother's name", "As on your Class 10 certificate"),
    ("email", "Email", "you@example.com"),
    ("address", "Address (house, street, area)", ""),
    ("district", "District", ""),
    ("pincode", "PIN code", "6 digits"),
    ("nationality", "Nationality", "Indian"),
    ("school_10", "Class 10 school", ""),
    ("roll_10", "Class 10 roll / seat number", ""),
    ("year_10", "Class 10 passing year", "e.g. 2025"),
    ("board_12", "Class 12 board", "e.g. CBSE"),
    ("school_12", "Class 12 school / college", ""),
    ("roll_12", "Class 12 roll / seat number (after the exam)", ""),
    ("year_12", "Class 12 passing year", "e.g. 2027"),
]

# key, label, keywords matched against the page's field label/name/id/placeholder (first match wins; most specific first)
MATCH = [
    ("father_name", "Father's name", ["father"]),
    ("mother_name", "Mother's name", ["mother"]),
    ("full_name", "Candidate's name", ["candidate name", "candidate's name", "full name", "name of candidate", "applicant name", "student name", "candidatename", "fullname"]),
    ("first_name", "First name", ["first name", "firstname", "given name"]),
    ("last_name", "Last name / surname", ["last name", "lastname", "surname"]),
    ("dob", "Date of birth", ["date of birth", "dob", "birth date", "birthdate"]),
    ("gender", "Gender", ["gender", "sex"]),
    ("category", "Category", ["category", "caste category", "social category"]),
    ("pwd", "Person with disability", ["pwd", "disab", "divyang", "pwbd"]),
    ("mobile", "Mobile number", ["mobile", "phone", "contact no", "contact number"]),
    ("email", "Email", ["email", "e-mail", "mail id"]),
    ("pincode", "PIN code", ["pin code", "pincode", "postal code", "zip"]),
    ("district", "District", ["district"]),
    ("city", "City / town", ["city", "town", "village"]),
    ("state", "State", ["state of eligibility", "domicile state", "state"]),
    ("address", "Address", ["address", "house", "street", "locality"]),
    ("nationality", "Nationality", ["nationality", "citizenship"]),
    ("roll_10", "Class 10 roll number", ["10th roll", "class 10 roll", "x roll", "ssc seat", "ssc roll", "10th seat"]),
    ("year_10", "Class 10 passing year", ["10th passing", "year of passing 10", "class 10 year", "ssc year", "10th year"]),
    ("percent_10", "Class 10 percentage", ["10th percent", "class 10 percent", "ssc percent", "10th marks", "x percentage"]),
    ("school_10", "Class 10 school", ["10th school", "class 10 school", "ssc school"]),
    ("roll_12", "Class 12 roll number", ["12th roll", "class 12 roll", "xii roll", "hsc seat", "hsc roll", "12th seat"]),
    ("year_12", "Class 12 passing year", ["12th passing", "year of passing 12", "class 12 year", "hsc year", "12th year", "year of passing"]),
    ("percent_12", "Class 12 percentage", ["12th percent", "class 12 percent", "hsc percent", "12th marks", "xii percentage"]),
    ("board_12", "Class 12 board", ["12th board", "class 12 board", "qualifying board", "hsc board", "board"]),
    ("school_12", "Class 12 school", ["12th school", "class 12 school", "hsc college", "school name", "institution"]),
]
# file inputs: doc_type, keywords
FILE_MATCH = [("signature", ["signature", "sign"]), ("thumb", ["thumb"]), ("postcard_photo", ["postcard"]),
              ("photo", ["photo", "photograph", "picture", "image"]), ("marksheet_10", ["10th", "class 10", "ssc", "matric"]),
              ("marksheet_12", ["12th", "class 12", "hsc"]), ("caste", ["caste", "category certificate", "community"]),
              ("ncl", ["non creamy", "non-creamy", "ncl"]), ("ews", ["ews"]), ("domicile", ["domicile", "nativity"]),
              ("pwd", ["pwd", "disability", "udid"]), ("income", ["income"])]
REQUIRED = ["full_name", "dob", "gender", "category", "father_name", "mother_name", "mobile", "email", "address", "state", "pincode"]


def form_details(student):
    return (db.jload(student.get("prefs"), {}) or {}).get("form", {}) or {}


def values(student):
    f = form_details(student)
    name = (student.get("name") or "").strip()
    parts = name.split()
    v = {
        "full_name": name.upper() or None, "first_name": parts[0].upper() if parts else None,
        "last_name": parts[-1].upper() if len(parts) > 1 else None, "dob": transform(student.get("dob"), "dd/mm/yyyy"),
        "gender": GENDER.get(student.get("gender")), "category": CATEGORY_NTA.get(student.get("category")),
        "pwd": ("Yes" if student.get("pwd") else "No") if student.get("category") else None,
        "mobile": transform(student.get("phone"), "last10"), "email": f.get("email") or student.get("email"),
        "city": student.get("city"), "state": student.get("domicile_state"), "nationality": f.get("nationality") or "Indian",
        "percent_10": student.get("marks_10"), "percent_12": student.get("marks_12"),
        "board_12": f.get("board_12") or student.get("board"),
    }
    for k, *_ in FORM_DETAILS:
        if k not in v or v[k] in (None, ""):
            v[k] = f.get(k) or v.get(k)
    for k in ("father_name", "mother_name", "school_10", "school_12"):
        if v.get(k):
            v[k] = str(v[k]).upper()
    return {k: (str(x) if isinstance(x, (int, float)) else x) for k, x in v.items() if x not in (None, "")}


def universal(student):
    vals = values(student)
    have_docs = {d["doc_type"] for d in db.q("SELECT DISTINCT doc_type FROM documents WHERE student_id=?", (student["id"],))}
    return {"fields": [{"key": k, "label": label, "keywords": kw, "value": vals.get(k)} for k, label, kw in MATCH],
            "files": [{"doc_type": t, "keywords": kw} for t, kw in FILE_MATCH if t in have_docs],
            "never": list(NEVER_FILL)}


def readiness(student, exam_id):
    """How ready one application form is: answers Kite has, what's missing, documents, and the deadline."""
    from . import documents
    e = db.q1("SELECT id, name, official_url, documents FROM exams WHERE id=?", (exam_id,))
    if not e:
        return None
    vals = values(student)
    labels = {k: label for k, label, _ in MATCH}
    answers = [{"key": k, "label": labels.get(k, k), "value": vals[k]} for k, *_ in MATCH if vals.get(k)]
    missing = [{"key": k, "label": labels[k]} for k in REQUIRED if not vals.get(k)]
    needed = documents._exam_doc_types(db.jload(e["documents"], []), student) | {"photo", "signature"}
    v = {i["doc_type"]: i for i in documents.vault(student)["items"]}
    docs = [{"doc_type": t, "label": documents.DOC_TYPES.get(t, (t,))[0], "status": (v.get(t) or {}).get("status", "missing")} for t in sorted(needed)]
    today = dt.date.today().isoformat()
    ev = db.q1("""SELECT kind, title, date, end_date, confirmed, source_url FROM exam_events WHERE exam_id=?
                  AND kind IN ('registration_window','registration_close','registration_open','correction') AND COALESCE(end_date, date) >= ?
                  ORDER BY COALESCE(end_date, date) LIMIT 1""", (exam_id, today))
    deadline = None
    if ev:
        d = ev["end_date"] or ev["date"]
        deadline = {"title": ev["title"], "date": d, "days": (dt.date.fromisoformat(d) - dt.date.today()).days,
                    "open_now": ev["date"] <= today <= d, "confirmed": bool(ev["confirmed"]), "source": ev["source_url"]}
    has_map = bool(db.q1("SELECT 1 FROM portal_field_maps WHERE portal_id=?", (exam_id,)))
    done = len(REQUIRED) - len(missing) + sum(1 for d in docs if d["status"] in ("ready", "expiring"))
    total = len(REQUIRED) + len(docs)
    app = db.q1("SELECT status, application_no FROM applications WHERE student_id=? AND exam_id=?", (student["id"], exam_id))
    return {"exam_id": exam_id, "exam": e["name"], "official_url": e["official_url"], "answers": answers, "missing": missing,
            "documents": docs, "percent": round(100 * done / total), "deadline": deadline, "portal_map": has_map,
            "application": app}
