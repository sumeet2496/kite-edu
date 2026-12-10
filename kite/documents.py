"""Document vault and checker: encrypted storage, photo/signature resizing to each
portal's rules, and flags for mismatched names/DOB and expired certificates."""
import datetime as dt
import difflib
import io
import json
import os
import re
import uuid

from cryptography.fernet import Fernet
from PIL import Image

from . import db

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
LEGACY_VAULT_DIR = os.path.join(DATA_DIR, "vault")  # old location inside the code folder (still read)


def vault_dir():
    """Encrypted uploads live next to the database (e.g. ~/kite-data/vault), never inside the code folder,
    so updating the code can't remove them and backups pick them up. KITE_VAULT_DIR overrides."""
    if os.environ.get("KITE_VAULT_DIR"):
        return os.environ["KITE_VAULT_DIR"]
    if db.DB_PATH and db.DB_PATH != ":memory:":
        return os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "vault")
    return LEGACY_VAULT_DIR

# How long common certificates stay valid (used when no expiry date is given).
VALIDITY = {
    "income": "Usually valid for the financial year it is issued for; most portals want the current one.",
    "ews": "Valid for the financial year it is issued for (based on previous year's income).",
    "ncl": "OBC non-creamy layer: Maharashtra CAP wants validity up to 31 March of the admission year; central portals want a recent one in the central format.",
    "caste": "Does not expire, but Maharashtra also needs a caste validity certificate.",
    "domicile": "Does not expire.",
    "pwd": "Check the validity printed on the certificate (UDID certificates are long term).",
}
NEEDS_RENEWAL_MONTHS = {"income": 12, "ews": 12, "ncl": 12}


def _key():
    k = os.environ.get("KITE_VAULT_KEY")
    if k:
        return k.encode()
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "vault.key")
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(Fernet.generate_key())
        os.chmod(path, 0o600)
    with open(path, "rb") as f:
        return f.read()


def encrypt_store(raw: bytes) -> str:
    os.makedirs(vault_dir(), exist_ok=True)
    name = uuid.uuid4().hex + ".bin"
    with open(os.path.join(vault_dir(), name), "wb") as f:
        f.write(Fernet(_key()).encrypt(raw))
    return name


def remove_file(name: str):
    for d in (vault_dir(), LEGACY_VAULT_DIR):
        try:
            os.remove(os.path.join(d, os.path.basename(name)))
        except OSError:
            pass


def decrypt_load(name: str) -> bytes:
    base = os.path.basename(name)
    path = next((os.path.join(d, base) for d in (vault_dir(), LEGACY_VAULT_DIR) if os.path.exists(os.path.join(d, base))),
                os.path.join(vault_dir(), base))
    with open(path, "rb") as f:
        return Fernet(_key()).decrypt(f.read())


def _norm_name(s):
    return re.sub(r"[^a-z ]", "", (s or "").lower()).split()


def name_similarity(a, b):
    """Order-insensitive comparison; Indian documents often swap surname/first name."""
    ta, tb = sorted(_norm_name(a)), sorted(_norm_name(b))
    if not ta or not tb:
        return None
    return round(difflib.SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio(), 2)


def try_ocr(raw):
    """Optional OCR if pytesseract + tesseract are installed. Returns text or None."""
    try:
        import pytesseract  # noqa
        return pytesseract.image_to_string(Image.open(io.BytesIO(raw)))
    except Exception:
        return None


def image_info(raw):
    try:
        im = Image.open(io.BytesIO(raw))
        return {"format": im.format, "width": im.width, "height": im.height}
    except Exception:
        return None


def resize_to_spec(raw, spec):
    """Resize/compress an image to fit {min_kb,max_kb,width,height,format}. Returns bytes."""
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = spec.get("width"), spec.get("height")
    if w and h:
        # crop to aspect ratio, then resize
        ratio = w / h
        if im.width / im.height > ratio:
            nw = int(im.height * ratio)
            im = im.crop(((im.width - nw) // 2, 0, (im.width - nw) // 2 + nw, im.height))
        else:
            nh = int(im.width / ratio)
            im = im.crop((0, (im.height - nh) // 2, im.width, (im.height - nh) // 2 + nh))
        im = im.resize((w, h), Image.LANCZOS)
    lo, hi = spec.get("min_kb", 0) * 1024, spec.get("max_kb", 10_000) * 1024
    best = None
    for quality in range(95, 9, -5):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        size = buf.tell()
        best = buf.getvalue()
        if size <= hi:
            break
    if len(best) < lo:  # too small: save at max quality with less compression
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=100, subsampling=0)
        best = buf.getvalue()
    if len(best) < lo:  # very plain images: pad with a JPEG comment (does not change the picture) to reach the portal's minimum
        need = min(60000, lo - len(best) + 512)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=100, subsampling=0, comment=b"Kite " + b" " * need)
        best = buf.getvalue()
    return best


def check(student, doc_type, raw, filename, mime, name_on_doc=None, dob_on_doc=None,
          issue_date=None, expiry_date=None, portal=None):
    issues, ok = [], []
    size_kb = round(len(raw) / 1024, 1)
    info = image_info(raw) if (mime or "").startswith("image") else None

    if doc_type in ("photo", "signature"):
        exam = db.q1("SELECT photo_spec, name FROM exams WHERE id=?", (portal or "jee-main",))
        spec = (db.jload(exam["photo_spec"], {}) if exam else {}).get(doc_type, {})
        if not info:
            issues.append("Not a readable image. Upload a JPG/JPEG.")
        else:
            if spec.get("format") and info["format"] not in ("JPEG", "JPG"):
                issues.append(f"Format is {info['format']}; {exam['name']} wants JPG/JPEG.")
            if spec and not (spec["min_kb"] <= size_kb <= spec["max_kb"]):
                issues.append(f"Size {size_kb} KB is outside {spec['min_kb']}–{spec['max_kb']} KB for {exam['name']}. Use 'Fix size' to resize.")
            else:
                ok.append(f"Size {size_kb} KB fits {exam['name'] if exam else 'portal'} limits.")
            if doc_type == "photo" and info["width"] > info["height"] * 1.05:
                issues.append("Photo is landscape; passport photos must be portrait.")

    profile_name = student.get("name")
    if not name_on_doc and info:
        text = try_ocr(raw)
        if text and profile_name:
            for line in text.splitlines():
                if name_similarity(line, profile_name) and name_similarity(line, profile_name) > 0.85:
                    name_on_doc = line.strip()
                    break
    if name_on_doc and profile_name:
        sim = name_similarity(name_on_doc, profile_name)
        if sim is not None and sim < 0.97:
            issues.append(f"Name on document '{name_on_doc}' differs from profile name '{profile_name}' (match {int(sim*100)}%). "
                          "Forms need the name exactly as on the Class 10 certificate; fix the mismatch before applying.")
        else:
            ok.append("Name matches profile.")
    if dob_on_doc and student.get("dob") and dob_on_doc != student["dob"]:
        issues.append(f"Date of birth on document {dob_on_doc} differs from profile {student['dob']}.")
    today = dt.date.today()
    if expiry_date:
        exp = dt.date.fromisoformat(expiry_date)
        if exp < today:
            issues.append(f"Certificate expired on {exp}. Apply for a new one now; it can take weeks.")
        elif (exp - today).days < 90:
            issues.append(f"Certificate expires on {exp} — before or during the admission season. Renew early.")
    elif issue_date and doc_type in NEEDS_RENEWAL_MONTHS:
        iss = dt.date.fromisoformat(issue_date)
        if (today - iss).days > 30 * NEEDS_RENEWAL_MONTHS[doc_type]:
            issues.append(f"Issued {iss}; {VALIDITY[doc_type]} Get a fresh one for this admission year.")
    if doc_type in VALIDITY:
        ok.append(VALIDITY[doc_type])
    if doc_type == "aadhaar":
        ok.append("Kite stores only the last 4 digits of Aadhaar on your profile. The file itself is stored encrypted.")
    return {"size_kb": size_kb, "image": info, "issues": issues, "notes": ok,
            "name_on_doc": name_on_doc}


def save(student, doc_type, raw, filename, mime, result, **meta):
    path = encrypt_store(raw)
    info = result.get("image") or {}
    return db.ex("""INSERT INTO documents(student_id,doc_type,filename,mime,size_bytes,width,height,name_on_doc,dob_on_doc,
                    issue_date,expiry_date,storage_path,issues) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (student["id"], doc_type, filename, mime, len(raw), info.get("width"), info.get("height"),
                  result.get("name_on_doc"), meta.get("dob_on_doc"), meta.get("issue_date"), meta.get("expiry_date"),
                  path, json.dumps(result["issues"])))


def checklist(student):
    """Document checklist for the student's profile, with what's done and what's missing."""
    have = {d["doc_type"]: d for d in db.q("SELECT * FROM documents WHERE student_id=? ORDER BY id", (student["id"],))}
    need = [("photo", "Passport photo"), ("signature", "Signature"), ("marksheet_10", "Class 10 marksheet/certificate (name & DOB source)"),
            ("aadhaar", "Aadhaar (name and DOB must match Class 10)"), ("apaar", "APAAR ID")]
    cat = student.get("category") or "GEN"
    if cat in ("SC", "ST", "OBC-NCL"):
        need.append(("caste", "Caste certificate"))
    if cat == "OBC-NCL":
        need.append(("ncl", "Non-creamy layer certificate (current year)"))
    if cat == "EWS":
        need.append(("ews", "EWS certificate (current financial year)"))
    if student.get("domicile_state") == "Maharashtra":
        need.append(("domicile", "Maharashtra domicile certificate"))
        if cat not in ("GEN", "EWS"):
            need.append(("caste_validity", "Caste validity certificate (Maharashtra CAP)"))
    if student.get("pwd"):
        need.append(("pwd", "PwD / UDID certificate"))
    need.append(("income", "Income certificate (for scholarships and fee waivers)"))
    out = []
    for t, label in need:
        d = have.get(t)
        out.append({"doc_type": t, "label": label, "uploaded": bool(d),
                    "issues": db.jload(d["issues"], []) if d else [], "document_id": d["id"] if d else None})
    return out


# ---------------- document vault: what's mandatory, why, and by when ----------------

# doc_type -> (label, how to get it, typical days to get it)
DOC_TYPES = {
    "photo": ("Passport-size photo", "Any photo studio: recent, white or light background, face clearly visible. Kite resizes it for each portal.", 1),
    "signature": ("Signature", "Sign in black ink on white paper and photograph or scan it. Kite resizes it for each portal.", 1),
    "marksheet_10": ("Class 10 marksheet / certificate", "From your board's results site (or DigiLocker) and your school. It is the source of your name and date of birth on every form.", 3),
    "marksheet_12": ("Class 12 marksheet", "From your board after results (DigiLocker has most boards). Needed at counselling and admission.", 3),
    "aadhaar": ("Aadhaar card (photo ID)", "Download e-Aadhaar from the UIDAI site. Name and date of birth must match your Class 10 certificate.", 1),
    "apaar": ("APAAR ID", "Created through your school or DigiLocker. Some portals now ask for it.", 7),
    "caste": ("Caste certificate", "Apply at your tehsil / SDM office or your state's online service portal.", 30),
    "caste_validity": ("Caste validity certificate", "Apply to your district caste scrutiny committee (Maharashtra). Takes weeks: apply early.", 60),
    "ncl": ("Non-creamy layer certificate (current year)", "Apply at the tehsil office or state portal. Central counselling wants the central-government format.", 21),
    "ews": ("EWS certificate (current year)", "Apply at the tehsil office or state portal; based on last year's family income.", 21),
    "domicile": ("Domicile / nativity certificate", "Apply at the tehsil office or your state's online service portal.", 21),
    "income": ("Income certificate", "Apply at the tehsil office or state portal. Needed for scholarships and fee waivers.", 15),
    "pwd": ("PwD / UDID certificate", "Apply on the UDID portal (swavlambancard.gov.in) or at a government hospital board.", 30),
    "leaving": ("School leaving / transfer certificate", "From your school after Class 12. Needed at admission.", 7),
    "thumb": ("Left thumb impression", "Press your left thumb in blue ink on white paper and scan it (NEET asks for it).", 1),
    "postcard_photo": ("Postcard-size photo (4\" x 6\")", "Same photo studio as your passport photo (NEET asks for it).", 1),
}
# words in an exam's document list -> doc_type ("category" is resolved from the student's category)
EXAM_DOC_WORDS = [("postcard", "postcard_photo"), ("thumb", "thumb"), ("photo id", "aadhaar"), ("passport or id", "aadhaar"),
                  ("photo", "photo"), ("signature", "signature"), ("class 10", "marksheet_10"), ("class 12", "marksheet_12"),
                  ("non-creamy", "ncl"), ("ews", "ews"), ("community", "category"), ("category", "category"), ("domicile", "domicile"),
                  ("nativity", "domicile"), ("citizenship", "domicile"), ("pwd", "pwd"), ("leaving", "leaving"), ("study certificate", "domicile"),
                  ("caste", "category"), ("marksheets", "marksheet_10"), ("id", "aadhaar")]
CATEGORY_DOCS = {"SC": ["caste"], "ST": ["caste"], "OBC-NCL": ["caste", "ncl"], "EWS": ["ews"]}


def _exam_doc_types(exam_docs, student):
    cat = student.get("category") or "GEN"
    out = set()
    for label in exam_docs or []:
        low = label.lower()
        t = next((t for w, t in EXAM_DOC_WORDS if w in low), None)
        if t == "category":
            out.update(CATEGORY_DOCS.get(cat, []))
        elif t in ("caste", "ncl", "ews") and t not in CATEGORY_DOCS.get(cat, []):
            continue  # a form listing e.g. "EWS certificate" only needs it from EWS students
        elif t == "pwd" and not student.get("pwd"):
            continue
        elif t:
            out.add(t)
    return out


def vault(student):
    """Every document this student needs: mandatory or optional, why, status, and the earliest form deadline it's needed by."""
    sid = student["id"]
    today = dt.date.today()
    cl = student.get("class_level") or 12
    cat = student.get("category") or "GEN"
    have = {}
    for d in db.q("SELECT * FROM documents WHERE student_id=? ORDER BY id", (sid,)):
        have[d["doc_type"]] = d  # latest upload wins
    need = {}  # doc_type -> {"mandatory": bool, "why": set}

    def want(t, why, mandatory=True):
        e = need.setdefault(t, {"mandatory": False, "why": []})
        e["mandatory"] = e["mandatory"] or mandatory
        if why not in e["why"]:
            e["why"].append(why)

    for t in ("photo", "signature", "marksheet_10", "aadhaar"):
        want(t, "Asked on almost every application form")
    for t in CATEGORY_DOCS.get(cat, []):
        want(t, f"Needed to claim {cat} seats and fee relaxations")
    if student.get("pwd"):
        want("pwd", "Needed to claim PwD seats and relaxations")
    if student.get("domicile_state") == "Maharashtra":
        want("domicile", "Maharashtra CAP state-quota seats")
        if cat not in ("GEN", "EWS"):
            want("caste_validity", "Maharashtra CAP needs it for reserved seats")
    if cl >= 13:
        want("marksheet_12", "You've finished Class 12: forms ask for your marks")
    else:
        want("marksheet_12", "Needed after your results, at counselling and admission", mandatory=False)
    want("leaving", "Needed when you join a college", mandatory=False)
    want("apaar", "Some portals now ask for it", mandatory=False)
    want("income", "For scholarships and fee waivers", mandatory=bool(student.get("income_lakh") and student["income_lakh"] <= 8))

    # tracked exams: what each form asks for, and its next deadline
    exams = db.q("""SELECT e.id, e.name, e.documents, e.official_url FROM student_exams se JOIN exams e ON e.id=se.exam_id
                    WHERE se.student_id=?""", (sid,))
    deadlines = {}
    for e in exams:
        ev = db.q1("""SELECT kind, title, COALESCE(end_date, date) d, confirmed, source_url FROM exam_events
                      WHERE exam_id=? AND kind IN ('registration_close','registration_window','correction') AND COALESCE(end_date, date) >= ?
                      ORDER BY d LIMIT 1""", (e["id"], today.isoformat()))
        for t in _exam_doc_types(db.jload(e["documents"], []), student):
            want(t, f"{e['name']} form asks for it")
            if ev:
                deadlines.setdefault(t, []).append({"exam": e["name"], "exam_id": e["id"], "date": ev["d"], "title": ev["title"],
                                                    "days": (dt.date.fromisoformat(ev["d"]) - today).days, "confirmed": bool(ev["confirmed"]),
                                                    "source": ev["source_url"]})
    items = []
    for t, n in need.items():
        label, how, days_to_get = DOC_TYPES.get(t, (t, "", 7))
        d = have.get(t)
        issues = db.jload(d["issues"], []) if d else []
        status = "missing"
        if d:
            status = "fix" if issues else "ready"
            if d.get("expiry_date"):
                left = (dt.date.fromisoformat(d["expiry_date"]) - today).days
                status = "expired" if left < 0 else ("expiring" if left < 90 and status == "ready" else status)
        dl = sorted(deadlines.get(t, []), key=lambda x: x["date"])
        nxt = dl[0] if dl else None
        urgent = bool(status in ("missing", "fix", "expired") and nxt and (nxt["days"] <= 21 or nxt["days"] <= days_to_get + 7))
        items.append({"doc_type": t, "label": label, "mandatory": n["mandatory"] or bool(dl), "why": n["why"], "status": status,
                      "issues": issues, "document_id": d["id"] if d else None, "filename": d["filename"] if d else None,
                      "uploaded_at": d["created_at"] if d else None, "expiry_date": d["expiry_date"] if d else None,
                      "needed_by": dl, "next_deadline": nxt, "urgent": urgent, "how_to_get": how, "days_to_get": days_to_get,
                      "start_by": (dt.date.fromisoformat(nxt["date"]) - dt.timedelta(days=days_to_get)).isoformat() if nxt and status == "missing" else None})
    order = {"expired": 0, "missing": 1, "fix": 2, "expiring": 3, "ready": 4}
    items.sort(key=lambda i: (not i["urgent"], not i["mandatory"], order[i["status"]], (i["next_deadline"] or {}).get("date") or "9999"))
    mand = [i for i in items if i["mandatory"]]
    return {"items": items,
            "summary": {"mandatory_total": len(mand), "mandatory_ready": sum(1 for i in mand if i["status"] in ("ready", "expiring")),
                        "urgent": sum(1 for i in items if i["urgent"]), "optional_total": len(items) - len(mand)},
            "deadlines": sorted({(x["exam"], x["date"], x["days"], x["confirmed"]) for v in deadlines.values() for x in v}, key=lambda x: x[1])}
