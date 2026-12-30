"""Database layer. SQLite for local development; the schema is plain SQL so it
moves to PostgreSQL (with pgvector for notice search) without changes to callers.

Design rule from the plan: facts (dates, eligibility, fees, cut-offs) live here,
are approved by a human, and carry their official source. The AI never invents them.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager

DB_PATH = os.environ.get("KITE_DB", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "kite.db"))
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT UNIQUE NOT NULL,      -- sha256 of the session token; the token itself is never stored
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP, last_seen TEXT, expires_at TEXT NOT NULL, user_agent TEXT
);
CREATE INDEX IF NOT EXISTS sessions_student ON sessions(student_id);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT UNIQUE NOT NULL,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL, used_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token TEXT UNIQUE NOT NULL,           -- web/app access token
    parent_token TEXT UNIQUE NOT NULL,    -- read-only parent view token
    phone TEXT UNIQUE,                    -- WhatsApp number (E.164, no +)
    name TEXT, dob TEXT, gender TEXT,
    class_level INTEGER,                  -- 9-12 or 13 (13 = drop / PP year)
    board TEXT, stream TEXT,              -- stream: PCM, PCB, PCMB, Commerce, Humanities
    subjects TEXT,                        -- JSON list
    marks_10 REAL, marks_12 REAL,         -- percentage (12 = expected/actual)
    marks_pcm REAL, marks_pcb REAL,       -- aggregate percentage in those subjects
    category TEXT DEFAULT 'GEN',          -- GEN, EWS, OBC-NCL, SC, ST
    domicile_state TEXT, pwd INTEGER DEFAULT 0,
    budget_lakh REAL,                     -- yearly budget in lakh rupees
    goals TEXT,                           -- JSON list: engineering, medicine, law, design, management, liberal-arts, science, commerce
    language TEXT DEFAULT 'en',           -- en, hi, mr
    parent_name TEXT, parent_phone TEXT,
    aadhaar_last4 TEXT,                   -- never the full number
    scores TEXT,                          -- JSON: {"jee-main": {"rank": 12000, "percentile": 98.1}, "cuet-ug": {"score": 720}}
    plan TEXT DEFAULT 'free',             -- free, pro, counselling_pro
    consent_status TEXT DEFAULT 'pending',-- pending, granted, revoked
    consent_token TEXT, consent_at TEXT,
    whatsapp_opt_in INTEGER DEFAULT 0,
    onboarding_step TEXT,                 -- WhatsApp flow state; NULL when done
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS exams (
    id TEXT PRIMARY KEY,                  -- e.g. jee-main
    name TEXT NOT NULL, body TEXT, category TEXT,   -- engineering, medicine, ...
    description TEXT, fee TEXT, official_url TEXT NOT NULL,
    photo_spec TEXT,                      -- JSON: {photo:{min_kb,max_kb,w,h,format}, signature:{...}}
    documents TEXT,                       -- JSON list
    eligibility_summary TEXT,
    status TEXT DEFAULT 'approved', verified_by TEXT, verified_at TEXT,
    is_sample INTEGER DEFAULT 1           -- 1 until checked against the 2027 bulletin
);

CREATE TABLE IF NOT EXISTS exam_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id TEXT NOT NULL REFERENCES exams(id),
    kind TEXT NOT NULL,                   -- registration_open, registration_close, correction, admit_card, exam, result, counselling
    title TEXT NOT NULL,
    date TEXT NOT NULL,                   -- ISO date
    end_date TEXT,
    confirmed INTEGER DEFAULT 0,          -- 1 = in an official notice; 0 = expected from past years
    source_url TEXT NOT NULL,
    notice_id INTEGER
);

CREATE TABLE IF NOT EXISTS eligibility_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL,            -- exam or college_route
    target_id TEXT NOT NULL,
    rule TEXT NOT NULL,                   -- JSON, evaluated by rules.py (plain code, not AI)
    explanation TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS colleges (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT, state TEXT,
    type TEXT,                            -- IIT, NIT, IIIT, GFTI, State, Private, Central University, NLU, AIIMS, Medical
    nirf_rank INTEGER, hostel INTEGER DEFAULT 1, website TEXT,
    is_sample INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    college_id TEXT NOT NULL REFERENCES colleges(id),
    name TEXT NOT NULL,                   -- e.g. B.Tech Computer Science
    goal TEXT,                            -- maps to student goals
    route TEXT NOT NULL,                  -- JoSAA, MHT-CET CAP, CSAS, MCC, Private, CLAT, IPMAT, UCEED, NID, NIFT, BITSAT
    exam_id TEXT,                         -- exam whose score/rank is used
    seats INTEGER, fee_lakh_per_year REAL,
    metric TEXT DEFAULT 'rank'            -- rank (lower is better), percentile or score (higher is better), holistic (no cut-off)
);

CREATE TABLE IF NOT EXISTS cutoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id),
    year INTEGER, round INTEGER, category TEXT, quota TEXT DEFAULT 'AI',
    gender_pool TEXT DEFAULT 'Gender-Neutral',
    opening_rank REAL, closing_rank REAL,  -- 'rank' columns hold the course metric (rank, percentile or score)
    source_url TEXT, is_sample INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS seat_matrix (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id),
    year INTEGER, category TEXT, quota TEXT, seats INTEGER
);

CREATE TABLE IF NOT EXISTS scholarships (
    id TEXT PRIMARY KEY, name TEXT, provider TEXT, amount TEXT,
    eligibility TEXT,                     -- JSON rule
    eligibility_text TEXT, deadline TEXT, confirmed INTEGER DEFAULT 0, official_url TEXT
);

CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id TEXT, title TEXT NOT NULL, body TEXT NOT NULL,
    url TEXT NOT NULL, published_on TEXT, fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'approved'
);
CREATE VIRTUAL TABLE IF NOT EXISTS notices_fts USING fts5(title, body, content='notices', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS notices_ai AFTER INSERT ON notices BEGIN
  INSERT INTO notices_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
END;
CREATE TRIGGER IF NOT EXISTS notices_au AFTER UPDATE ON notices BEGIN
  INSERT INTO notices_fts(notices_fts, rowid, title, body) VALUES('delete', old.id, old.title, old.body);
  INSERT INTO notices_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
END;

CREATE TABLE IF NOT EXISTS portal_field_maps (
    portal_id TEXT PRIMARY KEY,           -- e.g. jee-main
    name TEXT, url_pattern TEXT,          -- host match for the extension
    fields TEXT NOT NULL,                 -- JSON list: {selector, label, profile_field, transform}
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS form_guides (     -- how to fill each portal's form; used by the Forms agent
    exam_id TEXT PRIMARY KEY, portal_url TEXT,
    steps TEXT NOT NULL,                  -- JSON list: {step, title, fields[], student_must_do_themselves, tips[]}
    common_mistakes TEXT,                 -- JSON list
    source_url TEXT, is_sample INTEGER DEFAULT 1,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student_exams (
    student_id INTEGER, exam_id TEXT, added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, exam_id)
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL, event_id INTEGER,
    send_at TEXT NOT NULL,                -- ISO datetime (IST)
    message TEXT NOT NULL, kind TEXT DEFAULT 'event',   -- event, custom, change_alert, weekly_parent
    to_parent INTEGER DEFAULT 0,
    status TEXT DEFAULT 'scheduled',      -- scheduled, sent, cancelled, failed
    acted_on INTEGER DEFAULT 0, sent_at TEXT
);

CREATE TABLE IF NOT EXISTS outbox (           -- every outgoing WhatsApp message (sent or simulated)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT, body TEXT, template TEXT, status TEXT, provider_id TEXT, error TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (         -- conversation history (web + WhatsApp)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER, channel TEXT, role TEXT, content TEXT,
    sources TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL, doc_type TEXT NOT NULL,   -- photo, signature, marksheet_10, marksheet_12, aadhaar, caste, income, ews, domicile, ncl, pwd, apaar
    filename TEXT, mime TEXT, size_bytes INTEGER, width INTEGER, height INTEGER,
    name_on_doc TEXT, dob_on_doc TEXT, issue_date TEXT, expiry_date TEXT,
    storage_path TEXT,                    -- encrypted blob on disk
    issues TEXT,                          -- JSON list of problems found
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL, target TEXT NOT NULL,   -- exam or college name
    exam_id TEXT, status TEXT DEFAULT 'planned',          -- planned, form_started, submitted, admit_card, appeared, result, offer, accepted, rejected, withdrawn, joined
    application_no TEXT, fee_paid INTEGER DEFAULT 0, next_deadline TEXT, notes TEXT,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS choice_lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL, route TEXT, items TEXT NOT NULL,  -- JSON
    status TEXT DEFAULT 'draft',          -- draft, expert_review, reviewed
    expert_notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expert_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL, reason TEXT, summary TEXT,
    choice_list_id INTEGER, status TEXT DEFAULT 'open',   -- open, answered, closed
    expert_reply TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, answered_at TEXT
);

CREATE TABLE IF NOT EXISTS pending_changes (   -- admin CMS: nothing reaches users until approved
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL, record_id TEXT, operation TEXT NOT NULL,  -- insert, update
    payload TEXT NOT NULL, source_url TEXT NOT NULL, proposed_by TEXT,
    status TEXT DEFAULT 'pending', reviewed_by TEXT, reviewed_at TEXT, review_note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS shortlist (         -- paths (from catalog) the student is considering
    student_id INTEGER, path_id TEXT, added_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (student_id, path_id)
);

CREATE TABLE IF NOT EXISTS diagnostics (       -- Kite's short placement test (rough calibre signal)
    id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER, track TEXT, score REAL, max_score REAL,
    answers TEXT, taken_on TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS mock_tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER, exam_id TEXT, taken_on TEXT,
    score REAL, max_score REAL, subject_scores TEXT, notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS saved_colleges (   -- the student's own college list
    student_id INTEGER NOT NULL, course_id INTEGER NOT NULL,
    bucket TEXT DEFAULT 'target',          -- dream, target, safe
    note TEXT, added_by TEXT DEFAULT 'student', added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, course_id)
);

CREATE TABLE IF NOT EXISTS activity (         -- what changed in the student's journey, by them or by Kite's agent
    id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL,
    kind TEXT, text TEXT NOT NULL, tab TEXT, actor TEXT DEFAULT 'student',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS activity_student ON activity(student_id, id);

CREATE TABLE IF NOT EXISTS study_sessions (   -- study timer log
    id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL, day TEXT NOT NULL,
    minutes INTEGER NOT NULL, subject TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS study_student_day ON study_sessions(student_id, day);

CREATE TABLE IF NOT EXISTS score_history (    -- one row per student per day
    student_id INTEGER NOT NULL, day TEXT NOT NULL, prep INTEGER, readiness INTEGER,
    PRIMARY KEY (student_id, day)
);

CREATE TABLE IF NOT EXISTS agent_state (      -- dialogue memory per student (form walk-through, mock interview, pending question)
    student_id INTEGER PRIMARY KEY, state TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT, action TEXT, detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER, plan TEXT, amount_paise INTEGER,
    order_id TEXT, payment_id TEXT, status TEXT DEFAULT 'created',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cashfree_webhook_events (
    idempotency_key TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    if DB_PATH != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")  # safe concurrent reads while writing; needed for live backups
    return conn


_conn = None


def conn():
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


@contextmanager
def tx():
    with _lock:
        c = conn()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


MIGRATIONS = ["ALTER TABLE students ADD COLUMN interests TEXT", "ALTER TABLE courses ADD COLUMN fee_note TEXT", "ALTER TABLE courses ADD COLUMN fee_source TEXT",
              "ALTER TABLE students ADD COLUMN prefs TEXT", "ALTER TABLE students ADD COLUMN email TEXT",
              "ALTER TABLE students ADD COLUMN password_hash TEXT",
              "CREATE UNIQUE INDEX IF NOT EXISTS students_email ON students(email)",
              "ALTER TABLE students ADD COLUMN income_lakh REAL", "ALTER TABLE students ADD COLUMN city TEXT",
              "CREATE INDEX IF NOT EXISTS cutoffs_course ON cutoffs(course_id, category, year)",
              "CREATE INDEX IF NOT EXISTS cutoffs_source ON cutoffs(source_url, year)",
              "CREATE INDEX IF NOT EXISTS courses_college ON courses(college_id)",
              "ALTER TABLE expert_tickets ADD COLUMN topic TEXT", "ALTER TABLE expert_tickets ADD COLUMN channel TEXT",
              "ALTER TABLE expert_tickets ADD COLUMN preferred_time TEXT", "ALTER TABLE expert_tickets ADD COLUMN checkpoint TEXT",
              "ALTER TABLE expert_tickets ADD COLUMN context TEXT",
              """CREATE TABLE IF NOT EXISTS expert_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL,
                 sender TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""",
              "ALTER TABLE students ADD COLUMN supabase_uid TEXT",
              "CREATE UNIQUE INDEX IF NOT EXISTS students_supabase_uid ON students(supabase_uid)",
              "DROP TABLE IF EXISTS study_plans",
              "ALTER TABLE payments ADD COLUMN provider TEXT NOT NULL DEFAULT 'legacy'",
              "ALTER TABLE payments ADD COLUMN payment_session_id TEXT",
              "ALTER TABLE payments ADD COLUMN idempotency_key TEXT",
              "CREATE UNIQUE INDEX IF NOT EXISTS payments_order_id ON payments(order_id)",
              """CREATE TABLE IF NOT EXISTS explore_leads (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 contact TEXT NOT NULL,
                 stream TEXT,
                 status TEXT,
                 vibes TEXT,
                 shortlisted_career_ids TEXT,
                 feature_interest TEXT,
                 created_at TEXT NOT NULL)""",
              "ALTER TABLE explore_leads ADD COLUMN handle TEXT",
              "ALTER TABLE explore_leads ADD COLUMN goal TEXT",
              "ALTER TABLE explore_leads ADD COLUMN plan TEXT",
              "ALTER TABLE explore_leads ADD COLUMN plan_source TEXT",
              "ALTER TABLE explore_leads ADD COLUMN plan_requested INTEGER DEFAULT 0",
              "ALTER TABLE explore_leads ADD COLUMN pain_point TEXT",
              "ALTER TABLE explore_leads ADD COLUMN work_style TEXT",
              "ALTER TABLE explore_leads ADD COLUMN name TEXT"]


def init():
    with tx() as c:
        c.executescript(SCHEMA)
        for m in MIGRATIONS:
            try:
                c.execute(m)
            except sqlite3.OperationalError:
                pass  # already applied


def q(sql, args=()):
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql, args=()):
    with tx() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def audit(actor, action, detail):
    ex("INSERT INTO audit_log(actor, action, detail) VALUES (?,?,?)",
       (actor, action, json.dumps(detail, default=str) if not isinstance(detail, str) else detail))


def jload(v, default=None):
    if v is None or v == "":
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def reset_for_tests(path):
    global DB_PATH, _conn
    DB_PATH = path
    _conn = None
