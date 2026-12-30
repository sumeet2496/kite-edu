"""Student accounts, onboarding (web form and WhatsApp flow) and verifiable parent consent
(DPDP Act: a parent must approve before a minor's data is processed)."""
import datetime as dt
import json
import os
import secrets

from . import db, tools, whatsapp

PUBLIC_URL = lambda: os.environ.get("KITE_PUBLIC_URL", "http://localhost:8000")


def parent_features():
    """Parent consent links, parent view and weekly parent summaries. Off for now (KITE_PARENT_FEATURES=on restores them).
    Note: with this off, students under 18 are not asked for verifiable parent consent."""
    return os.environ.get("KITE_PARENT_FEATURES", "off").lower() == "on"


def grant_all_pending():
    """When parent features are off, nobody waits on a parent: mark pending accounts as consented (self)."""
    if parent_features():
        return 0
    rows = db.q("SELECT id, consent_token FROM students WHERE consent_status IS NULL OR consent_status!='granted'")
    for r in rows:
        grant_consent(r["consent_token"], via="self (parent features off)")
    return len(rows)


def create(fields, phone=None, channel="web"):
    token, ptoken, ctoken = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(16)
    phone = whatsapp.normalise_phone(phone) if phone else None
    sid = db.ex("INSERT INTO students(token, parent_token, consent_token, phone, onboarding_step) VALUES (?,?,?,?,?)",
                (token, ptoken, ctoken, phone, "consent_optin" if channel == "whatsapp" else None))
    if fields:
        save_onboarding(sid, fields)
    db.audit(f"student:{sid}", "created", {"channel": channel})
    return db.q1("SELECT * FROM students WHERE id=?", (sid,))


def save_onboarding(sid, f):
    f = dict(f)
    if f.get("aadhaar"):
        digits = "".join(c for c in str(f.pop("aadhaar")) if c.isdigit())
        if len(digits) >= 4:
            db.ex("UPDATE students SET aadhaar_last4=? WHERE id=?", (digits[-4:], sid))
    if f.get("parent_phone"):
        db.ex("UPDATE students SET parent_phone=? WHERE id=?", (whatsapp.normalise_phone(f.pop("parent_phone")), sid))
    if f.get("phone"):
        db.ex("UPDATE students SET phone=? WHERE id=?", (whatsapp.normalise_phone(f.pop("phone")), sid))
    if "whatsapp_opt_in" in f:
        db.ex("UPDATE students SET whatsapp_opt_in=? WHERE id=?", (1 if f.pop("whatsapp_opt_in") else 0, sid))
    tools.update_profile_fields(sid, f)


def is_minor(s):
    if not s.get("dob"):
        return True  # assume minor until we know
    dob = dt.date.fromisoformat(s["dob"])
    t = dt.date.today()
    return (t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))) < 18


def request_consent(sid):
    s = db.q1("SELECT * FROM students WHERE id=?", (sid,))
    link = f"{PUBLIC_URL()}/consent/{s['consent_token']}"
    if not parent_features():
        grant_consent(s["consent_token"], via="self (parent features off)")
        return {"status": "granted", "reason": "parent features are switched off"}
    if not is_minor(s):
        grant_consent(s["consent_token"], via="self (18+)")
        return {"status": "granted", "reason": "student is 18 or older"}
    if s.get("parent_phone"):
        whatsapp.send(s["parent_phone"],
                      f"Namaste! {s.get('name') or 'Your child'} has joined Kite, an admissions planning assistant. "
                      f"Because they are under 18, we need your consent before using their details (marks, category, documents). "
                      f"Review and approve here: {link}  (Reply STOP to opt out.)", force=True)
    return {"status": "pending", "consent_link": link}


def grant_consent(ctoken, via="parent link", parent_name=None):
    s = db.q1("SELECT * FROM students WHERE consent_token=?", (ctoken,))
    if not s:
        return None
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.ex("UPDATE students SET consent_status='granted', consent_at=?, whatsapp_opt_in=CASE WHEN phone IS NOT NULL THEN 1 ELSE whatsapp_opt_in END"
          + (", parent_name=COALESCE(parent_name, ?)" if parent_name else "") + " WHERE id=?",
          (now, parent_name, s["id"]) if parent_name else (now, s["id"]))
    db.audit(f"student:{s['id']}", "consent_granted", {"via": via, "at": now})
    s = db.q1("SELECT * FROM students WHERE id=?", (s["id"],))
    if s.get("phone"):
        whatsapp.send(s["phone"], "✅ Your parent approved Kite. Let's plan your path! Reply 'my plan' to see your route map.")
    if s.get("parent_phone") and parent_features():
        whatsapp.send(s["parent_phone"], f"Thank you. You'll get a weekly summary here. Read-only parent view: {PUBLIC_URL()}/parent.html#{s['parent_token']}", force=True)
    return s


def revoke_consent(ctoken):
    s = db.q1("SELECT * FROM students WHERE consent_token=?", (ctoken,))
    if s:
        db.ex("UPDATE students SET consent_status='revoked', whatsapp_opt_in=0 WHERE id=?", (s["id"],))
        db.ex("UPDATE reminders SET status='cancelled' WHERE student_id=? AND status='scheduled'", (s["id"],))
        db.audit(f"student:{s['id']}", "consent_revoked", {})
    return s


def whatsapp_onboarding(s, text):
    """Advances the WhatsApp onboarding flow. Returns the reply text, or None when onboarding is done."""
    step = s.get("onboarding_step")
    if not step:
        return None
    t = text.strip()
    k = [x for x in whatsapp.STEP_KEYS if parent_features() or x != "parent_phone"]
    if step not in k:
        step = k[-1]
    nxt = lambda: k[k.index(step) + 1] if k.index(step) + 1 < len(k) else None
    val, err = None, None
    if step == "consent_optin":
        if t.lower() in ("yes", "y", "haan", "ha", "हाँ", "हो", "ok"):
            db.ex("UPDATE students SET whatsapp_opt_in=1 WHERE id=?", (s["id"],))
        else:
            return "No problem. Reply YES whenever you'd like to start with Kite."
    elif step == "dob":
        try:
            d, m, y = [int(x) for x in t.replace("/", "-").replace(".", "-").split("-")]
            val = dt.date(y, m, d).isoformat()
        except ValueError:
            err = "Please send your date of birth as DD-MM-YYYY, e.g. 14-08-2009."
    elif step == "class_level":
        val = 13 if t.lower() in ("pp", "drop", "drop year", "dropper") else (int(t) if t in ("9", "10", "11", "12") else None)
        err = None if val else "Please reply 9, 10, 11, 12 or PP for a drop/PP year."
    elif step == "stream":
        val = {"pcm": "PCM", "pcb": "PCB", "pcmb": "PCMB", "commerce": "Commerce", "humanities": "Humanities", "arts": "Humanities"}.get(t.lower())
        err = None if val else "Please reply PCM, PCB, PCMB, Commerce or Humanities."
    elif step == "category":
        val = {"gen": "GEN", "general": "GEN", "open": "GEN", "ews": "EWS", "obc": "OBC-NCL", "obc-ncl": "OBC-NCL", "sc": "SC", "st": "ST"}.get(t.lower())
        err = None if val else "Please reply GEN, EWS, OBC-NCL, SC or ST."
    elif step == "goals":
        opts = ["technology", "health-sciences", "pharmacy", "law", "design", "management", "liberal-arts", "science",
                "commerce", "agriculture", "education", "hospitality", "aviation", "public-service", "sports"]
        val = [o for o in opts if o in t.lower() or o.split("-")[0] in t.lower()]
        err = None if val else "Reply with one or more of: " + ", ".join(opts)
    elif step == "language":
        val = {"en": "en", "english": "en", "hi": "hi", "hindi": "hi", "mr": "mr", "marathi": "mr"}.get(t.lower(), "en")
    elif step == "parent_phone":
        digits = "".join(c for c in t if c.isdigit())
        if len(digits) < 10:
            err = "Please send a 10-digit mobile number."
        else:
            val = digits
    else:
        val = t
    if err:
        return err
    if step != "consent_optin":
        save_onboarding(s["id"], {step: val})
    n = nxt()
    db.ex("UPDATE students SET onboarding_step=? WHERE id=?", (n, s["id"]))
    if n:
        return whatsapp.prompt_for(n)
    res = request_consent(s["id"])
    s = db.q1("SELECT * FROM students WHERE id=?", (s["id"],))
    if res["status"] == "granted":
        return "All set! ✅ Ask me anything — try 'my plan', 'JEE Main dates' or 'how do I fill the NEET form?'"
    return (f"Thanks {(s.get('name') or '').split(' ')[0]}! 🙏 We've sent your parent a consent request on WhatsApp. "
            f"Once they approve, I'll build your route plan. Meanwhile you can ask general questions like 'NEET dates'.\n"
            f"Your Kite app link: {PUBLIC_URL()}/#t={s['token']}")


def student_by_token(token):
    return db.q1("SELECT * FROM students WHERE token=?", (token,)) if token else None


def parent_summary(ptoken):
    s = db.q1("SELECT * FROM students WHERE parent_token=?", (ptoken,))
    if not s:
        return None
    from . import reminders, rules
    exams = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))]
    return {
        "student": {k: s[k] for k in ("name", "class_level", "stream", "board", "category", "domicile_state", "plan", "consent_status")},
        "goals": db.jload(s["goals"], []),
        "upcoming": rules.get_calendar(exams, dt.date.today().isoformat())[:12],
        "applications": db.q("SELECT target,status,next_deadline,application_no FROM applications WHERE student_id=? ORDER BY next_deadline", (s["id"],)),
        "documents": [{"label": d["label"], "uploaded": d["uploaded"], "issues": d["issues"]} for d in __import__("kite.documents", fromlist=["x"]).checklist(s)],
        "weekly_summary": reminders.weekly_parent_summary(s),
        "expert_tickets": db.q("SELECT id, reason, status, expert_reply, created_at FROM expert_tickets WHERE student_id=? ORDER BY id DESC LIMIT 5", (s["id"],)),
    }
