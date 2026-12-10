"""Human in the loop. Kite's agents do the routine work, but some moments need a real counsellor:
Kite marks these as checkpoints, suggests an expert there, and students can also ask a human any time.
Requests go to the expert desk (admin), replies come back in Kite and on WhatsApp, as a thread."""
import json
import os

from . import db

SLA = os.environ.get("KITE_EXPERT_SLA", "A Kite counsellor usually replies within 24 hours.")


def live():
    """Counsellors on the desk? Off until KITE_EXPERTS=on: the desk shows "coming soon" and takes no requests."""
    return os.environ.get("KITE_EXPERTS", "soon").lower() == "on"

TOPICS = [  # id, icon, title, what a counsellor helps with
    ("stream", "🧭", "Choosing a stream or career", "Unsure between Science, Commerce, Humanities or a diploma? Talk it through with a career counsellor."),
    ("exams", "🎯", "Which exams to take", "Build an exam strategy that fits your level, budget and goals."),
    ("colleges", "🏛️", "College shortlist", "Get your dream, target and safe list checked by someone who knows the colleges."),
    ("choice_list", "🗂️", "Counselling choice list review", "A counsellor reviews your JoSAA / MCC / CAP choice order before you lock it."),
    ("seat", "🪑", "Seat offer: accept, freeze, float or slide", "Decide what to do with an allotted seat before the deadline."),
    ("forms", "📝", "Form check before submitting", "A second pair of eyes on your application before you pay and submit."),
    ("documents", "📂", "Certificates and name mismatches", "Fix name/date mismatches, caste, domicile or income certificate problems."),
    ("money", "💰", "Fees, loans and scholarships", "Big money decisions: loans, management quota offers, fee waivers."),
    ("wellbeing", "💛", "Stress and pressure", "Feeling overwhelmed by exams or expectations? Talk to someone."),
    ("other", "💬", "Something else", "Anything Kite couldn't answer well."),
]
TOPIC = {t[0]: t for t in TOPICS}
CHANNELS = {"kite": "Reply here in Kite", "call": "Phone call", "whatsapp": "WhatsApp"}


def checkpoints(student):
    """Moments where Kite recommends a human. Each: {id, topic, title, why, required, context}."""
    sid = student["id"]
    out = []
    open_topics = {r["topic"] for r in db.q("SELECT topic FROM expert_tickets WHERE student_id=? AND status IN ('open','answered')", (sid,))}
    cl = student.get("class_level") or 12
    prefs = db.jload(student.get("prefs"), {}) or {}
    if cl <= 10 and len(prefs.get("stream_picks") or []) != 1 and not student.get("stream"):
        out.append({"id": "stream", "topic": "stream", "title": "Talk to a career counsellor about your stream",
                    "why": "Choosing a stream shapes the next 5 years. A 15-minute talk helps you and your parents decide.", "required": False})
    for c in db.q("SELECT id, route, status FROM choice_lists WHERE student_id=? AND status='draft' ORDER BY id DESC LIMIT 1", (sid,)):
        out.append({"id": f"choice_list:{c['id']}", "topic": "choice_list", "title": f"Get your {c['route']} choice list reviewed",
                    "why": "The order of choices decides which seat you get. Have a counsellor check it before you lock it.", "required": True,
                    "context": {"choice_list_id": c["id"]}})
    for a in db.q("SELECT exam_id, target FROM applications WHERE student_id=? AND status='offer'", (sid,)):
        out.append({"id": f"seat:{a['exam_id']}", "topic": "seat", "title": f"Talk to a counsellor before you respond to your {a['target']} seat",
                    "why": "Freeze, float or slide can't always be undone, and seat fees are at stake.", "required": True})
    if student.get("consent_status") == "granted":
        from . import documents
        bad = [i for i in documents.vault(student)["items"] if i["status"] in ("fix", "expired") and any("name" in x.lower() or "differs" in x.lower() for x in i["issues"])]
        if bad:
            out.append({"id": "documents", "topic": "documents", "title": f"Get help with your {bad[0]['label'].lower()}",
                        "why": "A name or date mismatch can get a form rejected. A counsellor can tell you how to correct it.", "required": False})
        from . import autofill
        for e in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (sid,)):
            f = autofill.readiness(student, e["exam_id"])
            if f and f["percent"] == 100 and f["deadline"] and f["deadline"]["days"] <= 10 and (f.get("application") or {}).get("status") in (None, "planned", "form_started"):
                out.append({"id": f"forms:{e['exam_id']}", "topic": "forms", "title": f"Get your {f['exam']} form checked before you submit",
                            "why": "Mistakes in category, name or exam centre are hard to fix after payment.", "required": False})
                break
    over = db.q1("""SELECT COUNT(*) n FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                    WHERE sc.student_id=? AND c.fee_lakh_per_year IS NOT NULL AND ? IS NOT NULL AND c.fee_lakh_per_year > ?""",
                 (sid, student.get("budget_lakh"), student.get("budget_lakh")))["n"]
    if over:
        out.append({"id": "money", "topic": "money", "title": "Talk to a counsellor about fees and loans",
                    "why": f"{over} college(s) on your list cost more than your budget. A counsellor can walk through aid and loans.", "required": False})
    from . import prep
    m = prep.mock_summary(sid)
    if m.get("trend") == "dropping" and len(m["tests"]) >= 3:
        out.append({"id": "wellbeing", "topic": "exams", "title": "Your mock scores are dropping: talk to a mentor",
                    "why": "A mentor can help you change your prep plan before the exam.", "required": False})
    for o in out:
        o["requested"] = o["topic"] in open_topics
        o["icon"] = TOPIC[o["topic"]][1]
    return out


def _summary(student):
    return {k: student.get(k) for k in ("name", "class_level", "stream", "category", "domicile_state", "marks_10", "marks_12")} | {
        "goals": db.jload(student.get("goals"), []), "exams": [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (student["id"],))],
        "scores": db.jload(student.get("scores"), {})}


def create(student, topic, message, channel="kite", preferred_time=None, checkpoint=None, choice_list_id=None):
    if not live():
        raise ValueError("Talking to a Kite counsellor is coming soon.")
    if topic not in TOPIC:
        topic = "other"
    if channel not in CHANNELS:
        channel = "kite"
    if channel in ("call", "whatsapp") and not student.get("phone"):
        raise ValueError("Add your mobile number first (Me → Profile), so the counsellor can reach you.")
    message = (message or "").strip()[:2000]
    if len(message) < 5:
        raise ValueError("Tell the counsellor a little about what you need.")
    tid = db.ex("""INSERT INTO expert_tickets(student_id, reason, summary, choice_list_id, topic, channel, preferred_time, checkpoint, context)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (student["id"], topic, message, choice_list_id, topic, channel, (preferred_time or "")[:60] or None, checkpoint,
                 json.dumps(_summary(student), default=str)))
    db.ex("INSERT INTO expert_messages(ticket_id, sender, body) VALUES (?,?,?)", (tid, "student", message))
    if choice_list_id:
        db.ex("UPDATE choice_lists SET status='expert_review' WHERE id=? AND student_id=?", (choice_list_id, student["id"]))
    return tid


def thread(tid):
    return db.q("SELECT sender, body, created_at FROM expert_messages WHERE ticket_id=? ORDER BY id", (tid,))


def my_requests(student):
    rows = db.q("SELECT * FROM expert_tickets WHERE student_id=? ORDER BY id DESC LIMIT 30", (student["id"],))
    for r in rows:
        r["messages"] = thread(r["id"]) or [{"sender": "student", "body": r["summary"], "created_at": r["created_at"]}] + (
            [{"sender": "expert", "body": r["expert_reply"], "created_at": r["answered_at"]}] if r.get("expert_reply") else [])
        r["topic_title"] = TOPIC.get(r.get("topic") or "other", TOPIC["other"])[2]
        r.pop("context", None)
    return rows


def follow_up(student, tid, body):
    t = db.q1("SELECT * FROM expert_tickets WHERE id=? AND student_id=?", (tid, student["id"]))
    if not t:
        raise LookupError
    body = (body or "").strip()[:2000]
    if not body:
        raise ValueError("Write a message first.")
    db.ex("INSERT INTO expert_messages(ticket_id, sender, body) VALUES (?,?,?)", (tid, "student", body))
    db.ex("UPDATE expert_tickets SET status='open' WHERE id=?", (tid,))
