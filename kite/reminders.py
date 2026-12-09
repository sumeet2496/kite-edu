"""Reminders: 7 days, 2 days and on the day for every event of a student's exams;
alerts when an approved notice changes a date; weekly parent summary. A background
thread delivers due reminders through WhatsApp (or the simulator outbox)."""
import datetime as dt
import threading
import time

from . import db, whatsapp

OFFSETS = [(7, "in 7 days"), (2, "in 2 days"), (0, "today")]
SEND_HOUR = 9  # 9am IST


def _fmt(d):
    return dt.date.fromisoformat(d).strftime("%d %b %Y")


def schedule_for_student_exam(student_id, exam_id):
    events = db.q("SELECT * FROM exam_events WHERE exam_id=?", (exam_id,))
    n = 0
    for ev in events:
        n += schedule_event(student_id, ev)
    return n


def schedule_event(student_id, ev):
    today = dt.date.today()
    n = 0
    key_date = ev["end_date"] if ev["kind"] in ("registration_close", "correction", "counselling") and ev["end_date"] else ev["date"]
    for days, word in OFFSETS:
        when = dt.date.fromisoformat(key_date) - dt.timedelta(days=days)
        if when < today:
            continue
        exists = db.q1("SELECT id FROM reminders WHERE student_id=? AND event_id=? AND send_at LIKE ? AND status='scheduled'",
                       (student_id, ev["id"], when.isoformat() + "%"))
        if exists:
            continue
        status = "confirmed" if ev["confirmed"] else "expected (not yet confirmed — check the official site)"
        verb = "closes" if ev["kind"] in ("registration_close",) and ev["end_date"] else "is"
        msg = (f"⏰ Kite reminder: {ev['title']} {verb} {word} ({_fmt(key_date)}, {status}).\n"
               f"Official link: {ev['source_url']}")
        db.ex("INSERT INTO reminders(student_id,event_id,send_at,message,kind) VALUES (?,?,?,?,?)",
              (student_id, ev["id"], f"{when.isoformat()}T{SEND_HOUR:02d}:00:00", msg, "event"))
        n += 1
    return n


def add_custom(student_id, text, send_at):
    return db.ex("INSERT INTO reminders(student_id,send_at,message,kind) VALUES (?,?,?,?)",
                 (student_id, send_at, f"⏰ Kite reminder: {text}", "custom"))


def on_event_changed(event_id, old, new):
    """Called when the admin CMS approves a date change: cancel and reschedule, alert students."""
    ev = db.q1("SELECT * FROM exam_events WHERE id=?", (event_id,))
    db.ex("UPDATE reminders SET status='cancelled' WHERE event_id=? AND status='scheduled'", (event_id,))
    students = db.q("""SELECT s.* FROM students s JOIN student_exams se ON se.student_id=s.id WHERE se.exam_id=?""", (ev["exam_id"],))
    now = dt.datetime.now().isoformat(timespec="seconds")
    for s in students:
        msg = (f"📢 Date change: {ev['title']} moved from {_fmt(old)} to {_fmt(new)} as per the official notice.\n"
               f"Source: {ev['source_url']}")
        db.ex("INSERT INTO reminders(student_id,event_id,send_at,message,kind) VALUES (?,?,?,?,?)",
              (s["id"], event_id, now, msg, "change_alert"))
        schedule_event(s["id"], ev)
    return len(students)


def weekly_parent_summary(student):
    today = dt.date.today()
    nxt = (today + dt.timedelta(days=21)).isoformat()
    events = db.q("""SELECT ev.* FROM exam_events ev JOIN student_exams se ON se.exam_id=ev.exam_id
                     WHERE se.student_id=? AND COALESCE(ev.end_date, ev.date) BETWEEN ? AND ? ORDER BY ev.date""",
                  (student["id"], today.isoformat(), nxt))
    apps = db.q("SELECT target,status,next_deadline FROM applications WHERE student_id=?", (student["id"],))
    lines = [f"📋 Kite weekly update for {student.get('name') or 'your child'}"]
    lines.append("Next 3 weeks:" if events else "No exam dates in the next 3 weeks.")
    for e in events[:6]:
        lines.append(f"• {_fmt(e['date'])}: {e['title']}{'' if e['confirmed'] else ' (expected)'}")
    if apps:
        lines.append("Applications: " + "; ".join(f"{a['target']} – {a['status']}" for a in apps[:6]))
    lines.append("Read-only view: open the parent link Kite sent you.")
    return "\n".join(lines)


def queue_weekly_parent_summaries():
    from .students import parent_features
    if not parent_features():
        return 0
    now = dt.datetime.now().isoformat(timespec="seconds")
    n = 0
    for s in db.q("SELECT * FROM students WHERE parent_phone IS NOT NULL AND consent_status='granted'"):
        db.ex("INSERT INTO reminders(student_id,send_at,message,kind,to_parent) VALUES (?,?,?,?,1)",
              (s["id"], now, weekly_parent_summary(s), "weekly_parent"))
        n += 1
    return n


def deliver_due(now=None):
    now = (now or dt.datetime.now()).isoformat(timespec="seconds")
    due = db.q("""SELECT r.*, s.phone, s.parent_phone, s.consent_status FROM reminders r JOIN students s ON s.id=r.student_id
                  WHERE r.status='scheduled' AND r.send_at<=? ORDER BY r.send_at LIMIT 200""", (now,))
    sent = 0
    for r in due:
        if r["consent_status"] != "granted":
            continue  # nothing goes out until a parent has consented
        if r["to_parent"]:
            from .students import parent_features
            if not parent_features():
                db.ex("UPDATE reminders SET status='cancelled' WHERE id=?", (r["id"],))
                continue
        phone = r["parent_phone"] if r["to_parent"] else r["phone"]
        if not phone:
            db.ex("UPDATE reminders SET status='failed' WHERE id=?", (r["id"],))
            continue
        import os
        tpl = os.environ.get("WHATSAPP_REMINDER_TEMPLATE")
        whatsapp.send(phone, r["message"], template=tpl, template_params=[r["message"]] if tpl else None)
        db.ex("UPDATE reminders SET status='sent', sent_at=? WHERE id=?", (now, r["id"]))
        sent += 1
    return sent


_last_weekly = {"week": None}
_last_autopilot = {"day": None}


def _loop(interval):
    while True:
        try:
            deliver_due()
            today = dt.date.today()
            wk = today.isocalendar()[:2]
            if today.weekday() == 6 and dt.datetime.now().hour >= 18 and _last_weekly["week"] != wk:  # Sunday evening
                queue_weekly_parent_summaries()
                _last_weekly["week"] = wk
            if _last_autopilot["day"] != today and dt.datetime.now().hour >= 6:  # once a day: Autopilot for students who turned it on
                from .agent import autopilot
                autopilot.daily()
                _last_autopilot["day"] = today
        except Exception as e:  # noqa: BLE001
            db.audit("scheduler", "error", str(e))
        time.sleep(interval)


def start_scheduler(interval=60):
    t = threading.Thread(target=_loop, args=(interval,), daemon=True, name="kite-reminders")
    t.start()
    return t
