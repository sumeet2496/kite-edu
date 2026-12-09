"""Admin CMS logic: every change to facts is a pending change with an official source,
and reaches students only after a human approves it. Approving a date change alerts
affected students and reschedules their reminders."""
import datetime as dt
import json
import os

from . import db, reminders

ALLOWED_TABLES = {
    "exams": ["name", "body", "category", "description", "fee", "official_url", "photo_spec", "documents",
              "eligibility_summary", "status", "is_sample"],
    "exam_events": ["exam_id", "kind", "title", "date", "end_date", "confirmed", "source_url", "notice_id"],
    "eligibility_rules": ["target_type", "target_id", "rule", "explanation", "source_url"],
    "colleges": ["name", "city", "state", "type", "nirf_rank", "hostel", "website", "is_sample"],
    "courses": ["college_id", "name", "goal", "route", "exam_id", "seats", "fee_lakh_per_year", "metric"],
    "cutoffs": ["course_id", "year", "round", "category", "quota", "gender_pool", "opening_rank", "closing_rank", "source_url", "is_sample"],
    "scholarships": ["name", "provider", "amount", "eligibility", "eligibility_text", "deadline", "confirmed", "official_url"],
    "notices": ["exam_id", "title", "body", "url", "published_on", "status"],
    "form_guides": ["portal_url", "steps", "common_mistakes", "source_url", "is_sample"],
    "portal_field_maps": ["name", "url_pattern", "fields"],
}
TEXT_PK = {"exams", "colleges", "scholarships", "form_guides", "portal_field_maps"}
PK = {"form_guides": "exam_id", "portal_field_maps": "portal_id"}


def propose(table, operation, payload, source_url, proposed_by, record_id=None):
    if table not in ALLOWED_TABLES:
        raise ValueError(f"table {table} not editable")
    if not source_url:
        raise ValueError("every change needs the official source URL")
    return db.ex("""INSERT INTO pending_changes(table_name, record_id, operation, payload, source_url, proposed_by)
                    VALUES (?,?,?,?,?,?)""", (table, record_id, operation, json.dumps(payload, default=str), source_url, proposed_by))


def _jsonify(v):
    return json.dumps(v) if isinstance(v, (list, dict)) else v


def apply_change(change_id, reviewer, approve=True, note=None):
    ch = db.q1("SELECT * FROM pending_changes WHERE id=?", (change_id,))
    if not ch or ch["status"] != "pending":
        raise ValueError("change not pending")
    now = dt.datetime.now().isoformat(timespec="seconds")
    if not approve:
        db.ex("UPDATE pending_changes SET status='rejected', reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
              (reviewer, now, note, change_id))
        db.audit(reviewer, "reject_change", {"id": change_id})
        return {"status": "rejected"}
    table = ch["table_name"]
    payload = {k: _jsonify(v) for k, v in json.loads(ch["payload"]).items() if k in ALLOWED_TABLES[table] or k in ("id", PK.get(table))}
    pk = PK.get(table, "id")
    alerted = 0
    if ch["operation"] == "update":
        old = db.q1(f"SELECT * FROM {table} WHERE {pk}=?", (ch["record_id"],))
        if not old:
            raise ValueError("record not found")
        sets = {k: v for k, v in payload.items() if k in ALLOWED_TABLES[table]}
        db.ex(f"UPDATE {table} SET {', '.join(k+'=?' for k in sets)} WHERE {pk}=?", (*sets.values(), ch["record_id"]))
        if table == "exam_events" and "date" in sets and sets["date"] != old["date"]:
            alerted = reminders.on_event_changed(int(ch["record_id"]), old["date"], sets["date"])
        elif table == "exam_events" and "end_date" in sets and sets["end_date"] != old["end_date"]:
            alerted = reminders.on_event_changed(int(ch["record_id"]), old["end_date"] or old["date"], sets["end_date"])
    else:
        cols = list(payload)
        verb = "INSERT OR REPLACE" if table in TEXT_PK else "INSERT"
        new_id = db.ex(f"{verb} INTO {table}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", tuple(payload.values()))
        if table == "exam_events":  # schedule reminders for students already tracking this exam
            ev = db.q1("SELECT * FROM exam_events WHERE id=?", (new_id,))
            for s in db.q("SELECT student_id FROM student_exams WHERE exam_id=?", (ev["exam_id"],)):
                reminders.schedule_event(s["student_id"], ev)
    db.ex("UPDATE pending_changes SET status='approved', reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
          (reviewer, now, note, change_id))
    db.audit(reviewer, "approve_change", {"id": change_id, "table": table, "students_alerted": alerted})
    return {"status": "approved", "students_alerted": alerted}


def admin_token():
    return os.environ.get("KITE_ADMIN_TOKEN", "admin-dev-token")
