"""WhatsApp channel (Meta Cloud API). Without WHATSAPP_TOKEN set, messages are written
to the outbox table and shown in the admin "WhatsApp simulator" so the full flow can be
tested locally. Only opted-in users are messaged; reminders outside the 24-hour window
must use Meta-approved templates (set WHATSAPP_REMINDER_TEMPLATE)."""
import json
import os
import urllib.request

from . import db

GRAPH = "https://graph.facebook.com/v21.0"


def configured():
    return bool(os.environ.get("WHATSAPP_TOKEN") and os.environ.get("WHATSAPP_PHONE_NUMBER_ID"))


def send(phone, body, template=None, template_params=None, force=False):
    """Send a text (or template) message. Returns outbox id."""
    st = db.q1("SELECT whatsapp_opt_in FROM students WHERE phone=? OR parent_phone=?", (phone, phone))
    if not force and st is not None and not st["whatsapp_opt_in"]:
        return db.ex("INSERT INTO outbox(phone, body, template, status, error) VALUES (?,?,?,?,?)",
                     (phone, body, template, "blocked", "no opt-in"))
    if not configured():
        return db.ex("INSERT INTO outbox(phone, body, template, status) VALUES (?,?,?,?)", (phone, body, template, "simulated"))
    if template:
        payload = {"messaging_product": "whatsapp", "to": phone, "type": "template",
                   "template": {"name": template, "language": {"code": "en"},
                                "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in (template_params or [body])]}]}}
    else:
        payload = {"messaging_product": "whatsapp", "to": phone, "type": "text", "text": {"body": body[:4096]}}
    req = urllib.request.Request(f"{GRAPH}/{os.environ['WHATSAPP_PHONE_NUMBER_ID']}/messages",
                                 data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read())
        pid = (res.get("messages") or [{}])[0].get("id")
        return db.ex("INSERT INTO outbox(phone, body, template, status, provider_id) VALUES (?,?,?,?,?)", (phone, body, template, "sent", pid))
    except Exception as e:  # noqa: BLE001 - record and continue; reminders retry via status
        return db.ex("INSERT INTO outbox(phone, body, template, status, error) VALUES (?,?,?,?,?)", (phone, body, template, "failed", str(e)[:500]))


def parse_webhook(payload):
    """Yields (phone, text) for inbound text/button messages in a Meta webhook payload."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for m in change.get("value", {}).get("messages", []) or []:
                text = (m.get("text") or {}).get("body") or (m.get("button") or {}).get("text") \
                    or ((m.get("interactive") or {}).get("button_reply") or {}).get("title")
                if text:
                    yield m.get("from"), text


# ---- Onboarding flow over WhatsApp (same profile as the web form) ----

STEPS = [
    ("consent_optin", "Welcome to Kite! 🪁 I help you plan exams and college admissions from Class 11 until you join college.\n\nReply YES to get updates and reminders on WhatsApp (you can stop anytime by sending STOP)."),
    ("name", "What's your full name, exactly as on your Class 10 certificate?"),
    ("dob", "Your date of birth? (DD-MM-YYYY)"),
    ("class_level", "Which stage are you at? Reply 9, 10, 11, 12, or PP if you're taking a drop/PP year."),
    ("stream", "Your stream? Reply PCM, PCB, PCMB, Commerce or Humanities."),
    ("board", "Your board? (CBSE, ICSE, Maharashtra State Board, other)"),
    ("category", "Category? Reply GEN, EWS, OBC-NCL, SC or ST."),
    ("domicile_state", "Which state is your domicile? (e.g. Maharashtra)"),
    ("goals", "What do you want to study? Reply with one or more: engineering, medicine, law, design, management, liberal-arts, science, commerce."),
    ("language", "Preferred language? Reply EN (English), HI (हिंदी) or MR (मराठी)."),
    ("parent_phone", "Last step: your parent's WhatsApp number (10 digits). We'll ask them for consent — the law requires a parent's OK for students under 18."),
]
STEP_KEYS = [s[0] for s in STEPS]


def prompt_for(step):
    return dict(STEPS)[step]


def normalise_phone(p):
    digits = "".join(ch for ch in (p or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return digits
