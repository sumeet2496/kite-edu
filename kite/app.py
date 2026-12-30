"""Kite backend (FastAPI). Run:  .venv/bin/uvicorn kite.app:app --reload"""
import datetime as dt
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env():
    # .env.local wins over .env for local development; real environment variables win over both.
    for name in (".env.local", ".env"):
        p = ROOT / name
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    v = v.strip()
                    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                        v = v[1:-1]
                    os.environ.setdefault(k.strip(), v)


_load_env()

from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from . import accounts, after10, backup, careers, experts, features, flow, profiling, readiness, agent, autofill, calibre, official_cutoffs, catalog, cms, institutes, journey, prep, counselling, db, documents, explore_leads, llm, payments, phase1_api, reminders, rules, seed, students, tools, whatsapp, supabase  # noqa: E402

import logging  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402

PRODUCTION = os.environ.get("KITE_ENV") == "production"
log = logging.getLogger("kite")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
for _noisy in ("httpx", "httpx2", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)


def check_production_config():
    """Refuse to start a public server with development defaults."""
    if not PRODUCTION:
        return []
    problems = []
    if os.environ.get("KITE_ADMIN_TOKEN", "admin-dev-token") in ("", "admin-dev-token") or len(os.environ.get("KITE_ADMIN_TOKEN", "")) < 24:
        problems.append("KITE_ADMIN_TOKEN must be a long random secret")
    if not os.environ.get("KITE_VAULT_KEY"):
        problems.append("KITE_VAULT_KEY must be set (Fernet key) so encrypted documents survive redeploys")
    if not os.environ.get("KITE_PUBLIC_URL", "").startswith("https://"):
        problems.append("KITE_PUBLIC_URL must be your https:// address (used in reset links)")
    if not os.environ.get("KITE_DB"):
        problems.append("KITE_DB must point to a file on a persistent disk, e.g. /data/kite.db")
    if not supabase.enabled():
        problems.append("KITE_AUTH_BACKEND=supabase is required for production authentication")
    if not supabase.configured(require_secret=True):
        problems.append("SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and SUPABASE_SECRET_KEY must be configured")
    if payments.enabled() and not (os.environ.get("CASHFREE_APP_ID") and os.environ.get("CASHFREE_SECRET_KEY")):
        problems.append("CASHFREE_APP_ID and CASHFREE_SECRET_KEY must be configured when KITE_PAYMENTS=on")
    if problems:
        raise RuntimeError("Kite production config is incomplete:\n- " + "\n- ".join(problems))
    if not os.environ.get("KITE_SMTP_HOST"):
        log.warning("KITE_SMTP_HOST not set: password-reset emails will only be written to the log")
    return problems


app = FastAPI(title="Kite", version="0.1", docs_url=None if PRODUCTION else "/docs", redoc_url=None, openapi_url=None if PRODUCTION else "/openapi.json")
app.include_router(phase1_api.router)
WEB = ROOT / "web"


@app.middleware("http")
async def harden(request, call_next):
    t0 = time.time()
    try:
        resp = await call_next(request)
    except Exception:
        log.error("unhandled error on %s %s\n%s", request.method, request.url.path, traceback.format_exc())
        resp = JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
    if PRODUCTION:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
        ms = (time.time() - t0) * 1000
        if resp.status_code >= 500 or ms > 2000:
            log.warning("%s %s -> %s in %.0f ms", request.method, request.url.path, resp.status_code, ms)
    return resp


@app.on_event("startup")
def startup():
    check_production_config()
    db.init()
    seed.seed()
    institutes.load()
    official_cutoffs.load_all()
    students.grant_all_pending()
    if os.environ.get("KITE_SCHEDULER", "on") != "off":
        reminders.start_scheduler(int(os.environ.get("KITE_SCHEDULER_INTERVAL", "60")))


# ---------------- auth helpers ----------------

def _set_supabase_cookies(response, session):
    if not session.get("access_token") or not session.get("refresh_token"):
        raise HTTPException(502, "Supabase returned an incomplete session. Check Auth configuration and try again.")
    secure = PRODUCTION
    response.set_cookie("kite_access", session["access_token"], max_age=int(session.get("expires_in", 3600)),
                        httponly=True, secure=secure, samesite="lax", path="/")
    response.set_cookie("kite_refresh", session["refresh_token"], max_age=60 * 60 * 24 * 60,
                        httponly=True, secure=secure, samesite="lax", path="/")


def _clear_supabase_cookies(response):
    response.delete_cookie("kite_access", path="/", httponly=True, secure=PRODUCTION, samesite="lax")
    response.delete_cookie("kite_refresh", path="/", httponly=True, secure=PRODUCTION, samesite="lax")


def _student_for_supabase_user(user):
    user_id = (user or {}).get("id")
    return db.q1("SELECT * FROM students WHERE supabase_uid=?", (user_id,)) if user_id else None


def me(response: Response, x_kite_token: str = Header(None), token: str = None,
       kite_access: str = Cookie(None), kite_refresh: str = Cookie(None)):
    if supabase.enabled():
        if not supabase.configured():
            raise HTTPException(503, "Supabase authentication is enabled but not configured. See the Supabase setup guide.")
        if kite_access:
            try:
                user = supabase.user_for_token(kite_access)
                session = None
                if not user and kite_refresh:
                    session = supabase.refresh_session(kite_refresh)
                    user = supabase.user_for_token(session["access_token"]) if session else None
                    if session and user:
                        _set_supabase_cookies(response, session)
                student = _student_for_supabase_user(user)
                if student:
                    student["_supabase_access_token"] = session["access_token"] if session else kite_access
                    student["_supabase_uid"] = user["id"]
                    return student
                _clear_supabase_cookies(response)
            except supabase.SupabaseError as error:
                raise HTTPException(503, str(error)) from error
        if os.environ.get("KITE_AUTH_ALLOW_LEGACY") == "1":
            legacy = accounts.student_for_session(x_kite_token or token) or students.student_by_token(x_kite_token or token)
            if legacy:
                return legacy
        raise HTTPException(401, "Your session has expired or your profile needs to be migrated. Please log in again.")
    t = x_kite_token or token
    s = accounts.student_for_session(t) or students.student_by_token(t)
    if not s:
        raise HTTPException(401, "invalid or missing student token")
    return s


def consented(s=Depends(me)):
    if s["consent_status"] != "granted":
        raise HTTPException(403, "Parent consent is pending. Kite can use personal details only after a parent approves.")
    return s


def admin(x_admin_token: str = Header(None)):
    if x_admin_token != cms.admin_token():
        raise HTTPException(401, "admin token required")
    return "admin"


def need_plan(s, feature):
    if not payments.plan_allows(s, feature):
        raise HTTPException(402, f"This needs the {'Counselling Pro' if feature in ('counselling', 'expert_review') else 'Pro'} plan.")


# ---------------- onboarding & profile ----------------

def _client(req):
    return (req.headers.get("x-forwarded-for", "").split(",")[0].strip() or (req.client.host if req.client else None)), req.headers.get("user-agent")


@app.post("/api/signup")
async def signup(req: Request, response: Response):
    body = await req.json()
    phone = body.pop("phone", None)
    ident, password = (body.pop("login", None) or "").strip(), body.pop("password", None)
    if supabase.enabled():
        if not supabase.configured(require_secret=True):
            raise HTTPException(503, "Supabase authentication is enabled but not configured. Set the Supabase variables in .env; see the setup guide.")
        if not ident or not password:
            raise HTTPException(400, "Add an email or mobile number and password to create your account.")
        try:
            kind, val = accounts.normalise_identifier(ident)
            accounts._check_password_rules(password)
            auth_response = supabase.sign_up(kind, val, password, {"name": str(body.get("name") or "")[:100]})
        except accounts.AuthError as error:
            raise HTTPException(400, str(error)) from error
        except supabase.SupabaseError as error:
            status = 409 if "already exists" in str(error).lower() else 400
            raise HTTPException(status, str(error)) from error
        auth_user = auth_response.get("user") or auth_response
        user_id = auth_user.get("id")
        if not user_id:
            raise HTTPException(502, "Supabase created no user record. Check Auth settings and try again.")
        profile_phone = val if kind == "phone" else phone
        existing = db.q1("SELECT id FROM students WHERE supabase_uid=?", (user_id,))
        if existing:
            raise HTTPException(409, "This account already has a Kite profile. Log in instead.")
        exam_ids = [exam for exam in (body.pop("exams", None) or []) if isinstance(exam, str)][:12]
        student = students.create({}, phone=profile_phone)
        students.save_onboarding(student["id"], body)
        db.ex("UPDATE students SET supabase_uid=?, email=CASE WHEN ?='email' THEN ? ELSE email END WHERE id=?",
              (user_id, kind, val, student["id"]))
        consent = students.request_consent(student["id"])
        for exam_id in exam_ids:
            tools.run("add_exam", student["id"], {"exam_id": exam_id})
        readiness.activity(student["id"], "Joined Kite and set up your profile", "me", "milestone")
        tools.update_profile_fields(student["id"], {"prefs": {"autopilot": body.get("autopilot", True) is not False}})
        student = db.q1("SELECT * FROM students WHERE id=?", (student["id"],))
        profile_data = {
            "class_level": student.get("class_level"),
            "stream": student.get("stream"),
            "interests": db.jload(student.get("interests"), []),
            "goals": db.jload(student.get("goals"), []),
            "preferences": db.jload(student.get("prefs"), {}),
        }
        try:
            supabase.upsert_student_profile(user_id, profile_data)
        except supabase.SupabaseError as error:
            log.exception("Supabase student profile write failed for user %s", user_id)
            raise HTTPException(503, "Your login was created, but Kite could not save your profile to Supabase. Contact support before trying signup again.") from error
        access_token = auth_response.get("access_token")
        if access_token:
            _set_supabase_cookies(response, auth_response)
        try:
            from .agent import autopilot
            autopilot.run(student["id"])
        except Exception:
            log.exception("first Autopilot run failed")
        if not access_token:
            destination = "your inbox" if kind == "email" else "your phone"
            return {"token": None, "auth_mode": "supabase", "requires_email_confirmation": True,
                    "message": f"Check {destination} to verify your account, then log in to continue.",
                    "consent": consent, "profile": tools.public_profile(student)}
        return {"token": "supabase-cookie-session", "auth_mode": "supabase",
                "consent": consent, "profile": tools.public_profile(student)}
    if ident or password:  # validate before creating anything
        try:
            kind, val = accounts.normalise_identifier(ident)
            accounts._check_password_rules(password)
        except accounts.AuthError as e:
            raise HTTPException(400, str(e))
        if db.q1(f"SELECT id FROM students WHERE {kind}=?", (val,)):
            raise HTTPException(409, f"An account with this {'email' if kind == 'email' else 'mobile number'} already exists. Log in instead.")
    exam_ids = [e for e in (body.pop("exams", None) or []) if isinstance(e, str)][:12]
    if phone and db.q1("SELECT id FROM students WHERE phone=?", (whatsapp.normalise_phone(phone),)):
        raise HTTPException(409, "This WhatsApp number is already registered. Use your Kite link or message Kite on WhatsApp.")
    s = students.create({}, phone=phone)
    students.save_onboarding(s["id"], body)
    consent = students.request_consent(s["id"])
    for ex in exam_ids:  # exams the student said they're taking: track + remind
        tools.run("add_exam", s["id"], {"exam_id": ex})
    if ident:
        accounts.set_credentials(s["id"], ident, password)
    readiness.activity(s["id"], "Joined Kite and set up your profile", "me", "milestone")
    tools.update_profile_fields(s["id"], {"prefs": {"autopilot": body.get("autopilot", True) is not False}})
    try:  # first Autopilot run: track fitting exams, make a plan, build a college list where Kite can
        from .agent import autopilot
        autopilot.run(s["id"])
    except Exception:
        log.exception("first autopilot run failed")
    s = db.q1("SELECT * FROM students WHERE id=?", (s["id"],))
    ip, ua = _client(req)
    return {"token": accounts.new_session(s["id"], ua), "consent": consent, "profile": tools.public_profile(s)}


# ---------------- accounts ----------------

def _auth(fn, *a, **k):
    try:
        return fn(*a, **k)
    except accounts.AuthError as e:
        raise HTTPException(400, str(e))


@app.post("/api/auth/login")
async def auth_login(req: Request, response: Response):
    b = await req.json()
    ip, ua = _client(req)
    if supabase.enabled():
        try:
            kind, value = accounts.normalise_identifier(b.get("login"))
            auth_session = supabase.sign_in(kind, value, b.get("password") or "")
        except accounts.AuthError as error:
            raise HTTPException(400, str(error)) from error
        except supabase.SupabaseError as error:
            raise HTTPException(400, str(error)) from error
        user = auth_session.get("user") or {}
        student = _student_for_supabase_user(user)
        if not student:
            raise HTTPException(403, "Your account has no Kite profile yet. Contact support to complete the migration.")
        _set_supabase_cookies(response, auth_session)
        db.audit(f"student:{student['id']}", "login", {"provider": "supabase"})
        return {"token": "supabase-cookie-session", "auth_mode": "supabase", "profile": tools.public_profile(student)}
    s, tok = _auth(accounts.login, b.get("login"), b.get("password"), ip=ip, user_agent=ua)
    return {"token": tok, "profile": tools.public_profile(s)}


@app.post("/api/auth/logout")
def auth_logout(response: Response, x_kite_token: str = Header(None), kite_access: str = Cookie(None)):
    if supabase.enabled():
        try:
            supabase.sign_out(kite_access)
        except supabase.SupabaseError as error:
            log.warning("Supabase logout failed: %s", error)
        _clear_supabase_cookies(response)
    accounts.end_session(x_kite_token)
    return {"ok": True}


@app.post("/api/auth/credentials")
async def auth_credentials(req: Request, s=Depends(me)):
    """Save an email/phone + password for an account made before logins existed (or change the email/phone)."""
    b = await req.json()
    if s.get("password_hash") and not accounts.check_password(b.get("current_password") or "", s["password_hash"]):
        raise HTTPException(400, "Your current password isn't right.")
    kind, val = _auth(accounts.set_credentials, s["id"], b.get("login"), b.get("password"))
    return {"ok": True, kind: val}


@app.post("/api/auth/password")
async def auth_password(req: Request, s=Depends(me), x_kite_token: str = Header(None)):
    b = await req.json()
    if supabase.enabled():
        try:
            accounts._check_password_rules(b.get("password"))
            supabase.update_password(s["_supabase_access_token"], b.get("password"))
        except accounts.AuthError as error:
            raise HTTPException(400, str(error)) from error
        except supabase.SupabaseError as error:
            raise HTTPException(400, str(error)) from error
        return {"ok": True}
    _auth(accounts.change_password, s["id"], b.get("current_password"), b.get("password"), keep_session=x_kite_token)
    return {"ok": True}


@app.post("/api/auth/forgot")
async def auth_forgot(req: Request):
    b = await req.json()
    if supabase.enabled():
        try:
            kind, value = accounts.normalise_identifier(b.get("login"))
            if kind == "email":
                supabase.request_password_reset(value, students.PUBLIC_URL())
        except (accounts.AuthError, supabase.SupabaseError) as error:
            log.warning("Supabase password reset could not be initiated: %s", error)
        return {"ok": True, "message": "If an account exists, we've sent a password reset link to its email."}
    _auth(accounts.request_reset, b.get("login"), students.PUBLIC_URL())
    return {"ok": True, "message": "If an account exists, we've sent a reset link to that email or WhatsApp number."}


@app.post("/api/auth/recovery-session")
async def auth_recovery_session(req: Request, response: Response):
    b = await req.json()
    if not supabase.enabled():
        raise HTTPException(404, "Supabase password recovery is not enabled.")
    access_token, refresh_token = b.get("access_token"), b.get("refresh_token")
    try:
        user = supabase.user_for_token(access_token)
    except supabase.SupabaseError as error:
        raise HTTPException(400, str(error)) from error
    if not user or not refresh_token:
        raise HTTPException(400, "That password reset link is invalid or expired. Request a new one.")
    _set_supabase_cookies(response, {"access_token": access_token, "refresh_token": refresh_token,
                                     "expires_in": b.get("expires_in", 3600)})
    return {"ok": True}


@app.post("/api/auth/reset")
async def auth_reset(req: Request, response: Response, kite_access: str = Cookie(None)):
    b = await req.json()
    if supabase.enabled():
        if not kite_access:
            raise HTTPException(401, "Open the password reset link from your email first.")
        try:
            accounts._check_password_rules(b.get("password"))
            supabase.update_password(kite_access, b.get("password"))
            auth_user = supabase.user_for_token(kite_access)
        except accounts.AuthError as error:
            raise HTTPException(400, str(error)) from error
        except supabase.SupabaseError as error:
            raise HTTPException(400, str(error)) from error
        if not _student_for_supabase_user(auth_user):
            raise HTTPException(403, "Your account has no Kite profile yet. Contact support.")
        return {"token": "supabase-cookie-session", "auth_mode": "supabase"}
    ip, ua = _client(req)
    return {"token": _auth(accounts.reset_password, b.get("token"), b.get("password"), user_agent=ua)}


@app.post("/api/auth/logout-all")
def auth_logout_all(response: Response, s=Depends(me)):
    if supabase.enabled():
        try:
            supabase.sign_out(s.get("_supabase_access_token"), global_scope=True)
        except supabase.SupabaseError as error:
            raise HTTPException(503, str(error)) from error
        _clear_supabase_cookies(response)
    accounts.end_all_sessions(s["id"])
    return {"ok": True}


@app.get("/api/onboarding")
def onboarding_meta():
    """Choices for the sign-up form: career interests, goals, and relevant entry routes."""
    names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams WHERE status='approved'")
             if e["id"] not in catalog.EXCLUDED_EXAMS}
    process_stages = [
        {"id": stage, "label": label, "questions": [
            {"key": q[0], "question": q[1], "why": q[2], "type": q[3], "options": q[4] or []}
            for q in profiling.STAGE_QUESTIONS[stage]
        ]}
        for stage, label in profiling.STAGE_LABELS.items()
    ]
    return {"interests": catalog.INTEREST_LABELS,
            "goal_exams": {g: [{"id": e, "name": names[e]} for e in ex if e in names] for g, ex in rules.GOAL_EXAMS.items()
                           if g not in {"engineering", "medicine"}},
            "process_stages": process_stages}


@app.get("/api/institutes")
def list_institutes(q: str = None, state: str = None, category: str = None, ranked: int = 0, sort: str = "rank", page: int = 1):
    """All-India directory from NIRF 2025: ranked lists, rank bands and every participating institution."""
    page = max(1, min(page, 400))
    out = institutes.search(q=q, state=state, category=category, ranked=bool(ranked), sort=sort, limit=24, offset=(page - 1) * 24)
    out["page"] = page
    return out


@app.get("/api/institutes/facets")
def institute_facets():
    return institutes.facets()


@app.get("/api/institutes/compare")
def compare_institutes(ids: str = ""):
    return {"institutes": institutes.get(ids.split(","))}


@app.get("/api/me")
def get_me(s=Depends(me)):
    p = tools.public_profile(s)
    p["parent_link"] = f"/parent.html#{s['parent_token']}" if students.parent_features() else None
    p["parent_features"] = students.parent_features()
    p["link_code"] = s["token"]  # stable code for the calendar feed and the autofill extension (not a login)
    p["consent_link"] = f"/consent/{s['consent_token']}" if s["consent_status"] != "granted" else None
    p["is_minor"] = students.is_minor(s)
    p["my_exams"] = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))]
    return p


@app.patch("/api/me")
async def patch_me(req: Request, s=Depends(me)):
    body = await req.json()
    if "prefs" in body:
        old_prefs = db.jload(s.get("prefs"), {}) or {}
        new_prefs = body["prefs"]
        if new_prefs.get("stage") and new_prefs["stage"] != old_prefs.get("stage"):
            new_prefs["stage_answers"] = {}
            new_prefs["skipped"] = {
                key: value for key, value in (old_prefs.get("skipped") or {}).items()
                if not key.startswith("stage_")
            }
    if s["consent_status"] != "granted" and set(body) - {"name", "phone", "parent_phone", "parent_name", "language", "dob"}:
        raise HTTPException(403, "Parent consent is pending.")
    students.save_onboarding(s["id"], body)
    if supabase.enabled() and s.get("_supabase_uid"):
        updated = db.q1("SELECT * FROM students WHERE id=?", (s["id"],))
        try:
            supabase.update_student_profile(s["_supabase_uid"], {
                "class_level": updated.get("class_level"),
                "stream": updated.get("stream"),
                "interests": db.jload(updated.get("interests"), []),
                "goals": db.jload(updated.get("goals"), []),
                "preferences": db.jload(updated.get("prefs"), {}),
            })
            if "name" in body:
                supabase.update_profile(s["_supabase_uid"], updated.get("name") or "")
        except supabase.SupabaseError as error:
            log.exception("Supabase profile update failed for user %s", s["_supabase_uid"])
            raise HTTPException(503, "Kite couldn't save this profile change to Supabase. Please try again.") from error
    if "dob" in body or "parent_phone" in body:
        if s["consent_status"] != "granted":
            students.request_consent(s["id"])
    return get_me(students.student_by_token(s["token"]))


# ---------------- consent ----------------

@app.get("/consent/{ctoken}", response_class=HTMLResponse)
def consent_page(ctoken: str):
    s = db.q1("SELECT name, consent_status FROM students WHERE consent_token=?", (ctoken,))
    if not s:
        return HTMLResponse("<h2>Link not valid.</h2>", 404)
    html = (WEB / "consent.html").read_text().replace("{{NAME}}", (s["name"] or "your child").replace("<", "")) \
        .replace("{{STATUS}}", s["consent_status"]).replace("{{TOKEN}}", ctoken)
    return HTMLResponse(html)


@app.post("/consent/{ctoken}/grant")
async def consent_grant(ctoken: str, req: Request):
    body = await req.json() if req.headers.get("content-type", "").startswith("application/json") else {}
    if not body.get("agree"):
        raise HTTPException(400, "Please tick the consent box.")
    s = students.grant_consent(ctoken, via="parent link", parent_name=body.get("parent_name"))
    if not s:
        raise HTTPException(404)
    return {"status": "granted"}


@app.post("/consent/{ctoken}/revoke")
def consent_revoke(ctoken: str):
    s = students.revoke_consent(ctoken)
    if not s:
        raise HTTPException(404)
    return {"status": "revoked"}


# every table that holds a student's own data (one row set per account)
STUDENT_TABLES = ["student_exams", "shortlist", "saved_colleges", "mock_tests", "diagnostics", "study_sessions",
                  "documents", "applications", "choice_lists", "reminders", "messages", "activity", "score_history",
                  "expert_tickets", "agent_state", "payments"]
LABELS = {"student_exams": "Exams tracked", "shortlist": "Courses shortlisted", "saved_colleges": "Colleges saved",
          "mock_tests": "Mock tests", "diagnostics": "Level tests", "study_sessions": "Study sessions",
          "documents": "Documents", "applications": "Applications", "choice_lists": "Choice lists", "reminders": "Reminders",
          "messages": "Chat messages", "activity": "Updates", "score_history": "Days of scores"}


@app.get("/api/me/data")
def my_data(s=Depends(me)):
    """What Kite has saved for this account, so students can see it's all kept."""
    counts = {LABELS[t]: db.q1(f"SELECT COUNT(*) n FROM {t} WHERE student_id=?", (s["id"],))["n"] for t in LABELS}
    last = db.q1("SELECT MAX(created_at) t FROM activity WHERE student_id=?", (s["id"],))["t"]
    return {"counts": counts, "last_update": last, "since": s.get("created_at"), "has_login": bool(s.get("password_hash")),
            "login": s.get("email") or s.get("phone"), "live": PRODUCTION}


@app.get("/api/me/export")
def export_me(s=Depends(me)):
    """Everything saved for this account as one JSON file (documents listed, not their contents)."""
    from fastapi.responses import JSONResponse
    profile = {k: v for k, v in s.items() if k not in ("password_hash", "token")}
    data = {"exported_at": dt.datetime.now().isoformat(timespec="seconds"), "profile": profile}
    for t in STUDENT_TABLES:
        rows = db.q(f"SELECT * FROM {t} WHERE student_id=?", (s["id"],))
        if t == "documents":
            rows = [{k: v for k, v in r.items() if k != "storage_path"} for r in rows]
        data[t] = rows
    return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="kite-my-data.json"'})


@app.post("/api/me/delete")
def delete_me(s=Depends(me)):
    """Right to erasure: removes the student's data and encrypted files."""
    for d in db.q("SELECT storage_path FROM documents WHERE student_id=?", (s["id"],)):
        documents.remove_file(d["storage_path"])
    db.ex("DELETE FROM expert_messages WHERE ticket_id IN (SELECT id FROM expert_tickets WHERE student_id=?)", (s["id"],))
    for t in STUDENT_TABLES + ["sessions", "password_resets"]:
        db.ex(f"DELETE FROM {t} WHERE student_id=?", (s["id"],))
    db.ex("DELETE FROM students WHERE id=?", (s["id"],))
    db.audit(f"student:{s['id']}", "deleted", {})
    return {"deleted": True}


# ---------------- agent chat ----------------

@app.post("/api/chat")
async def chat(req: Request, s=Depends(me)):
    body = await req.json()
    msg = (body.get("message") or "").strip()
    if not msg:
        raise HTTPException(400, "empty message")
    return agent.respond(s["id"], msg[:8000], channel="web")


@app.get("/api/chat/history")
def chat_history(s=Depends(me)):
    since = (db.jload(s.get("prefs"), {}) or {}).get("chat_since") or ""
    rows = db.q("SELECT role, content, sources, created_at FROM messages WHERE student_id=? AND created_at > ? ORDER BY id DESC LIMIT 60",
                (s["id"], since))
    return list(reversed([{**r, "meta": db.jload(r.pop("sources"), {})} for r in rows]))


@app.post("/api/chat/new")
def chat_new(s=Depends(me)):
    """Start a fresh conversation. Old messages are kept (Kite's memory), just not shown."""
    now = db.q1("SELECT CURRENT_TIMESTAMP t")["t"]
    tools.update_profile_fields(s["id"], {"prefs": {"chat_since": now}})
    db.ex("DELETE FROM agent_state WHERE student_id=?", (s["id"],))  # forget a half-finished form walk-through or interview
    return {"ok": True}


@app.get("/api/chat/suggestions")
def chat_suggestions(s=Depends(me)):
    """Questions worth asking right now, written from the student's own situation."""
    return features.chat_suggestions(s)


# ---------------- companion: journey, explore, prep ----------------

@app.get("/api/journey")
def get_journey(s=Depends(me)):
    return journey.compute(s)


@app.get("/api/explore")
def explore(stream: str = None, x_kite_token: str = Header(None)):
    s = accounts.student_for_session(x_kite_token) or students.student_by_token(x_kite_token)  # session or legacy token
    tags = db.jload(s.get("interests"), []) if s else []
    goals = db.jload(s.get("goals"), []) if s else []
    stream = stream or (s or {}).get("stream")
    shortlist = [r["path_id"] for r in db.q("SELECT path_id FROM shortlist WHERE student_id=?", (s["id"],))] if s else []
    names = {e["id"]: e for e in db.q("SELECT id, name, official_url, eligibility_summary FROM exams")
             if e["id"] not in catalog.EXCLUDED_EXAMS}
    opts = catalog.options_for(stream, tags, goals)
    for o in opts:
        o["shortlisted"] = o["id"] in shortlist
        o["exams"] = [e for e in o["exams"] if e not in catalog.EXCLUDED_EXAMS]
        o["exam_names"] = [{"id": e, **names[e]} for e in o["exams"] if e in names]
        o["admission_guidance"] = ("Check each linked exam's official notice and the college's admissions page; requirements can vary by course."
                                   if o["exam_names"] else "No shared entrance exam is mapped for this path. Check each college's official admissions process.")
    return {"streams": catalog.STREAMS, "stream": stream, "options": opts, "quiz": [{"q": q, "answers": list(a)} for q, a in catalog.QUIZ]}


@app.get("/api/after10")
def get_after10(x_kite_token: str = Header(None)):
    """Options after Class 10 (streams, diploma, ITI, open school), ranked for the student if logged in."""
    s = accounts.student_for_session(x_kite_token) or students.student_by_token(x_kite_token) or {}
    names = {e["id"]: e["name"] for e in db.q("SELECT id, name FROM exams") if e["id"] not in catalog.EXCLUDED_EXAMS}
    opts = after10.recommend(s)
    for o in opts:
        o["exams_after"] = [e for e in o["exams_after"] if e not in catalog.EXCLUDED_EXAMS]
        o["exam_names"] = [names.get(e, e) for e in o["exams_after"]]
    prefs = db.jload(s.get("prefs"), {}) or {}
    return {"options": opts, "checklist": [{"id": k, "title": t, "why": w, "tab": tab, "done": k in (prefs.get("class10_done") or [])}
                                           for k, t, w, tab in after10.CHECKLIST]}


@app.post("/api/after10/pick/{opt_id}")
def pick_after10(opt_id: str, s=Depends(me)):
    """Toggle an after-10th option on the student's shortlist."""
    if opt_id not in after10.BY_ID:
        raise HTTPException(404)
    prefs = db.jload(s.get("prefs"), {}) or {}
    picks = prefs.get("stream_picks") or []
    picks = [p for p in picks if p != opt_id] if opt_id in picks else picks + [opt_id]
    tools.update_profile_fields(s["id"], {"prefs": {"stream_picks": picks}})
    return {"picks": picks}


@app.post("/api/after10/done/{step}")
def done_after10(step: str, s=Depends(me)):
    prefs = db.jload(s.get("prefs"), {}) or {}
    done = set(prefs.get("class10_done") or [])
    done ^= {step}
    tools.update_profile_fields(s["id"], {"prefs": {"class10_done": sorted(done)}})
    return {"done": sorted(done)}


def _exam_label(eid):
    if eid == "combined":
        return "all your exams"
    return (db.q1("SELECT name FROM exams WHERE id=?", (eid,)) or {}).get("name", eid)


# ---------------- saved colleges, scores, activity, autopilot ----------------

@app.get("/api/saved-colleges")
def saved_colleges(s=Depends(me)):
    rows = db.q("""SELECT sc.course_id, sc.bucket, sc.note, sc.added_by, sc.added_at, c.name AS course, c.exam_id, c.route, c.metric,
                          co.id AS college_id, co.name AS college, co.city, co.state, co.type, co.nirf_rank, co.website
                   FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id JOIN colleges co ON co.id=c.college_id
                   WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?))
                   ORDER BY CASE sc.bucket WHEN 'dream' THEN 0 WHEN 'target' THEN 1 ELSE 2 END, sc.added_at""",
                (s["id"], *catalog.EXCLUDED_EXAMS))
    if rows:
        goals = rules.student_goals(s)
        s2 = dict(s, goals=json.dumps(goals)) if goals else s
        live = {m["course_id"]: m for m in rules.college_matches(s2, limit=None, include_unrated=True)}
        for r in rows:
            m = live.get(r["course_id"], {})
            r.update(chance=m.get("chance"), closing=m.get("closing_last_round"), last_year=m.get("last_year"),
                     your_value=m.get("your_value"), cutoff_source=m.get("cutoff_source"))
    return {"colleges": rows, "counts": {b: sum(1 for r in rows if r["bucket"] == b) for b in ("dream", "target", "safe")},
            "fit_check": backup.college_fit_check(s)}


@app.post("/api/saved-colleges/clear-kite")
def clear_kite_colleges(s=Depends(me)):
    ids = [r["course_id"] for r in db.q("SELECT course_id FROM saved_colleges WHERE student_id=? AND added_by='kite'", (s["id"],))]
    if ids:
        db.ex("DELETE FROM saved_colleges WHERE student_id=? AND added_by='kite'", (s["id"],))
        removed = sorted(set((db.jload(s.get("prefs"), {}) or {}).get("removed_colleges") or []) | set(ids))
        tools.update_profile_fields(s["id"], {"prefs": {"removed_colleges": removed}})
    return {"ok": True, "removed": len(ids)}


@app.post("/api/saved-colleges/{course_id}")
async def save_college(course_id: int, req: Request, s=Depends(me)):
    b = await req.json() if (req.headers.get("content-length") or "0") != "0" else {}
    c = db.q1("SELECT c.name, c.exam_id, co.name AS college FROM courses c JOIN colleges co ON co.id=c.college_id WHERE c.id=?", (course_id,))
    if not c:
        raise HTTPException(404)
    if c["exam_id"] in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This course is outside Kite's career guidance.")
    bucket = b.get("bucket") if b.get("bucket") in ("dream", "target", "safe") else "target"
    new = not db.q1("SELECT 1 FROM saved_colleges WHERE student_id=? AND course_id=?", (s["id"], course_id))
    db.ex("""INSERT INTO saved_colleges(student_id, course_id, bucket, note) VALUES (?,?,?,?)
             ON CONFLICT(student_id, course_id) DO UPDATE SET bucket=excluded.bucket, note=COALESCE(excluded.note, saved_colleges.note)""",
          (s["id"], course_id, bucket, (b.get("note") or None)))
    if new:
        readiness.activity(s["id"], f"Saved {c['college']} ({c['name']}) to your college list", "colleges", "college")
    return {"ok": True, "bucket": bucket}


@app.delete("/api/saved-colleges/{course_id}")
def unsave_college(course_id: int, s=Depends(me)):
    db.ex("DELETE FROM saved_colleges WHERE student_id=? AND course_id=?", (s["id"], course_id))
    removed = sorted(set((db.jload(s.get("prefs"), {}) or {}).get("removed_colleges") or []) | {course_id})
    tools.update_profile_fields(s["id"], {"prefs": {"removed_colleges": removed}})
    return {"ok": True}


@app.get("/api/scores")
def get_scores(s=Depends(me)):
    out = readiness.scores(s)
    has_supported_exam = any(r["exam_id"] not in catalog.EXCLUDED_EXAMS
                             for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],)))
    if not has_supported_exam:
        out["prep"] = None
        out["history"] = [{**r, "prep": None} for r in out["history"]]
    return out


@app.get("/api/activity")
def get_activity(s=Depends(me)):
    return {"items": readiness.recent_activity(s["id"], 20)}


@app.get("/api/autopilot")
def autopilot_preview(s=Depends(me)):
    from .agent import autopilot
    out = autopilot.run(s["id"], act=False)
    out["last_run"] = (db.jload(s.get("prefs"), {}) or {}).get("autopilot_last_run")
    return out


@app.post("/api/autopilot/run")
def autopilot_run(s=Depends(me)):
    from .agent import autopilot
    return autopilot.run(s["id"])


@app.post("/api/autopilot/toggle")
async def autopilot_toggle(req: Request, s=Depends(me)):
    on = bool((await req.json()).get("on"))
    tools.update_profile_fields(s["id"], {"prefs": {"autopilot": on}})
    readiness.activity(s["id"], "Turned Autopilot " + ("on: Kite will check your journey every day" if on else "off"), "home", "autopilot")
    return {"enabled": on}


@app.get("/api/predict")
def predict(exam: str, marks: float, category: str = "GEN", state: str = None, goal: str = None):
    """Public marks-to-rank predictor (no login needed)."""
    if exam in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This score predictor is not part of Kite's career explorer.")
    try:
        return features.predict(exam, marks, category, state, goal)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/study")
def study(s=Depends(me)):
    return features.study_summary(s)


@app.post("/api/study/session")
async def study_session(req: Request, s=Depends(me)):
    b = await req.json()
    features.log_study(s["id"], b.get("minutes") or 0, b.get("subject"))
    out = features.study_summary(s)
    if out["today"] >= out["goal"] and out["today"] - int(b.get("minutes") or 0) < out["goal"]:
        readiness.activity(s["id"], f"Hit today's study goal ({out['goal'] // 60} h) · streak {out['streak']} day(s)", "prep", "study")
    return out


@app.get("/api/compare")
def compare(ids: str, x_kite_token: str = Header(None)):
    s = accounts.student_for_session(x_kite_token) or students.student_by_token(x_kite_token)
    try:
        course_ids = [int(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(400, "ids must be course numbers")
    return {"courses": features.compare(course_ids, s)}


@app.get("/api/branches")
def branches():
    return list(features.BRANCHES)


@app.get("/api/stats")
def public_stats():
    """Headline numbers for the landing page, counted live from the database."""
    one = lambda sql: (db.q1(sql) or {}).get("n", 0)  # noqa: E731
    marks = ",".join("?" for _ in catalog.EXCLUDED_EXAMS)
    return {"colleges_with_cutoffs": db.q1(f"SELECT COUNT(DISTINCT c.college_id) n FROM cutoffs cu JOIN courses c ON c.id=cu.course_id WHERE c.exam_id NOT IN ({marks})",
                                             tuple(catalog.EXCLUDED_EXAMS))["n"],
            "cutoffs": db.q1(f"SELECT COUNT(*) n FROM cutoffs cu JOIN courses c ON c.id=cu.course_id WHERE c.exam_id NOT IN ({marks})",
                             tuple(catalog.EXCLUDED_EXAMS))["n"], "institutions": one("SELECT COUNT(*) n FROM institutes"),
            "exams": db.q1(f"SELECT COUNT(*) n FROM exams WHERE id NOT IN ({marks})",
                           tuple(catalog.EXCLUDED_EXAMS))["n"],
            "careers": len(catalog.DISCOVERY_PATHS), "after10": len(after10.OPTIONS),
            "scholarships": one("SELECT COUNT(*) n FROM scholarships")}


@app.post("/api/explore/quiz")
async def explore_quiz(req: Request, s=Depends(me)):
    b = await req.json()
    tags = catalog.score_quiz(b.get("answers", []))
    db.ex("UPDATE students SET interests=? WHERE id=?", (json.dumps(tags), s["id"]))
    return {"tags": tags, "top": [o["id"] for o in catalog.options_for(s.get("stream"), tags, db.jload(s.get("goals"), []))[:5]]}


@app.post("/api/shortlist/{path_id}")
def add_shortlist(path_id: str, s=Depends(me)):
    if path_id not in catalog.DISCOVERY_PATH_BY_ID:
        raise HTTPException(404)
    db.ex("INSERT OR IGNORE INTO shortlist(student_id, path_id) VALUES (?,?)", (s["id"], path_id))
    readiness.activity(s["id"], f"Shortlisted {catalog.PATH_BY_ID[path_id]['name']}", "explore", "shortlist")
    _autopilot_after_change(tools.get_student(s["id"]))
    return {"ok": True, "exams": catalog.PATH_BY_ID[path_id]["exams"]}


@app.delete("/api/shortlist/{path_id}")
def del_shortlist(path_id: str, s=Depends(me)):
    db.ex("DELETE FROM shortlist WHERE student_id=? AND path_id=?", (s["id"], path_id))
    return {"ok": True}


@app.get("/api/prep")
def prep_overview(exam_id: str = None, s=Depends(me)):
    mine = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))
            if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    exam_id = exam_id or ("combined" if len(mine) > 1 else (mine[0] if mine else None))
    if exam_id == "combined":
        syl, need = prep.merged_syllabus(mine)
        syllabus = {"exam_id": "combined", "subjects": syl, "subject_exams": need, "resources": prep.RESOURCES["common"],
                    "note": "One syllabus for all your exams: shared subjects appear once. Check each exam's information bulletin for exact topics."}
    else:
        syllabus = prep.syllabus(exam_id) if exam_id else None
    syllabus_exams = [e for e in mine if e in prep.SYLLABUS]
    exam_options = [{"id": r["id"], "name": r["name"], "tracked": r["id"] in mine,
                     "max_score": calibre.MODELS.get(r["id"], {}).get("max")}
                    for r in db.q("SELECT id,name FROM exams WHERE status='approved' ORDER BY name")
                    if r["id"] not in catalog.EXCLUDED_EXAMS]
    cutoff_exams = mine if exam_id == "combined" else ([exam_id] if exam_id else [])
    return {"exam_id": exam_id, "supported": (["combined"] if len(syllabus_exams) > 1 else []) + syllabus_exams,
            "mine": mine, "exam_options": exam_options,
            "syllabus": syllabus, "mocks": prep.mock_summary(s["id"], None if exam_id == "combined" else exam_id),
            "cutoffs": prep.official_cutoffs(s, cutoff_exams)}


@app.post("/api/prep/mock")
async def prep_mock(req: Request, s=Depends(consented)):
    b = await req.json()
    exam_id = b.get("exam_id")
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    tracked = db.q1("SELECT 1 FROM student_exams WHERE student_id=? AND exam_id=?", (s["id"], exam_id))
    if not tracked:
        raise HTTPException(400, "You can log a mock score only for an exam you are giving.")
    if float(b["score"]) < 0 or float(b["max_score"]) <= 0 or float(b["score"]) > float(b["max_score"]):
        raise HTTPException(400, "Mock score must be between 0 and its maximum.")
    out = prep.log_mock(s["id"], b["exam_id"], float(b["score"]), float(b["max_score"]), b.get("subject_scores"), b.get("taken_on"), b.get("notes"))
    readiness.activity(s["id"], f"Logged a {_exam_label(b['exam_id'])} mock: {float(b['score']):g}/{float(b['max_score']):g}", "prep", "prep")
    _autopilot_after_change(s)
    return out


# ---------------- planner data ----------------

@app.get("/api/exams")
def list_exams():
    rows = [r for r in db.q("SELECT id,name,body,category,official_url,fee,eligibility_summary,is_sample FROM exams WHERE status='approved' ORDER BY name")
            if r["id"] not in catalog.EXCLUDED_EXAMS]
    return rows


@app.get("/api/eligibility")
def eligibility(s=Depends(consented)):
    result = rules.check_eligibility(s)
    result["results"] = [r for r in result["results"] if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    return result


@app.get("/api/plan")
def plan(s=Depends(consented)):
    result = rules.route_plan(s)
    result["eligibility"] = [r for r in result["eligibility"] if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    result["exams"] = [e for e in result["exams"] if e not in catalog.EXCLUDED_EXAMS]
    result["events"] = [e for e in result["events"] if e["exam_id"] not in catalog.EXCLUDED_EXAMS]
    return result


def _opt_float(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except ValueError:
        raise HTTPException(400, "Invalid number")


@app.get("/api/colleges")
def colleges(goal: str = None, max_fee: str = None, s=Depends(consented)):
    rows = rules.college_matches(s, goal, _opt_float(max_fee), limit=3000)
    cap = {"target": 40, "reach": 30, "safe": 40, "holistic": 20, "unknown": 20, "unlikely": 30}
    seen, out = {}, []
    for r in rows:  # cap each band so safe bets don't crowd out targets and reaches
        seen[r["chance"]] = seen.get(r["chance"], 0) + 1
        if seen[r["chance"]] <= cap.get(r["chance"], 20):
            out.append(r)
    return out


@app.get("/api/eligible-colleges")
def eligible_colleges(q: str = None, goal: str = None, exam: str = None, state: str = None,
                      college_type: str = None, chance: str = None, max_fee: str = None,
                      sort: str = "nirf", page: int = 1, limit: int = 50, all_goals: int = 0,
                      college_id: str = None, cutoff_year: int = None, s=Depends(consented)):
    res = rules.eligible_colleges(s, q=q, goal=goal, exam=exam, state=state, college_type=college_type,
                                  chance=chance, max_fee=_opt_float(max_fee), sort=sort, page=page, limit=limit,
                                  all_goals=bool(all_goals), college_id=college_id, cutoff_year=cutoff_year)
    res["saved_ids"] = [r["course_id"] for r in db.q("""SELECT sc.course_id FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                                                        WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?))""",
                                                     (s["id"], *catalog.EXCLUDED_EXAMS))]
    return res


# ---------------- calibre: where the student stands ----------------

@app.get("/api/calibre")
def get_calibre(s=Depends(consented)):
    out = calibre.summary(s)
    out["estimates"] = [e for e in out["estimates"] if e["exam_id"] not in catalog.EXCLUDED_EXAMS]
    out["models"] = {k: v for k, v in out["models"].items() if k not in catalog.EXCLUDED_EXAMS}
    out["has_signal"] = any(estimate.get("basis") for estimate in out["estimates"])
    return out


@app.get("/api/diagnostic")
def get_diagnostic(track: str = None, s=Depends(consented)):
    raise HTTPException(404, "The exam-level diagnostic is no longer part of Kite's career guidance.")


@app.post("/api/diagnostic")
async def post_diagnostic(req: Request, s=Depends(consented)):
    raise HTTPException(404, "The exam-level diagnostic is no longer part of Kite's career guidance.")


@app.post("/api/results")
async def post_result(req: Request, s=Depends(consented)):
    """The student's real exam result: the strongest evidence, replaces mock-based estimates."""
    b = await req.json()
    ex = b.get("exam_id")
    if ex in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    if not db.q1("SELECT id FROM exams WHERE id=?", (ex,)):
        raise HTTPException(404, "Unknown exam")
    vals = {}
    for k, lo, hi in (("score", 0, 1000), ("percentile", 0, 100), ("rank", 1, 3_000_000), ("category_rank", 1, 3_000_000)):
        if b.get(k) not in (None, ""):
            v = float(b[k])
            if not lo <= v <= hi:
                raise HTTPException(400, f"{k} looks wrong")
            vals[k] = int(v) if k.endswith("rank") else v
    if not vals:
        raise HTTPException(400, "Enter a score, percentile or rank")
    tools.update_profile_fields(s["id"], {"scores": {ex: vals}})
    return calibre.summary(students.student_by_token(s["token"]))


@app.get("/api/calendar")
def calendar(exams: str = None, s=Depends(me)):
    ids = exams.split(",") if exams else [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))]
    ids = [e for e in ids if e not in catalog.EXCLUDED_EXAMS]
    if exams:
        return rules.get_calendar(ids)
    return rules.get_calendar(ids or [e["id"] for e in db.q("SELECT id FROM exams") if e["id"] not in catalog.EXCLUDED_EXAMS])


@app.get("/api/calendar.ics")
def calendar_ics(token: str):
    s = students.student_by_token(token)
    if not s:
        raise HTTPException(401)
    ids = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))
           if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Kite//Admissions//EN", "X-WR-CALNAME:Kite exam dates"]
    for e in rules.get_calendar(ids):
        d = e["date"].replace("-", "")
        end = (dt.date.fromisoformat(e["end_date"] or e["date"]) + dt.timedelta(days=1)).isoformat().replace("-", "")
        lines += ["BEGIN:VEVENT", f"UID:kite-{e['id']}@kite", f"DTSTART;VALUE=DATE:{d}", f"DTEND;VALUE=DATE:{end}",
                  f"SUMMARY:{e['title']}", f"DESCRIPTION:{e['label']}. Official: {e['source_url']}", f"URL:{e['source_url']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines), media_type="text/calendar")


@app.post("/api/my-exams/{exam_id}")
def add_my_exam(exam_id: str, s=Depends(consented)):
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    out = tools.run("add_exam", s["id"], {"exam_id": exam_id})
    if out.get("error"):
        raise HTTPException(404, out["error"])
    readiness.activity(s["id"], f"Started tracking {_exam_label(exam_id)} (dates and reminders on)", "calendar", "exam")
    return out


@app.delete("/api/my-exams/{exam_id}")
def remove_my_exam(exam_id: str, s=Depends(consented)):
    db.ex("DELETE FROM student_exams WHERE student_id=? AND exam_id=?", (s["id"], exam_id))
    db.ex("""UPDATE reminders SET status='cancelled' WHERE student_id=? AND status='scheduled'
             AND event_id IN (SELECT id FROM exam_events WHERE exam_id=?)""", (s["id"], exam_id))
    return {"removed": exam_id}


@app.get("/api/scholarships")
def scholarships(s=Depends(consented)):
    return rules.scholarship_matches(s)


@app.get("/api/reminders")
def my_reminders(s=Depends(me)):
    return db.q("SELECT id, send_at, message, kind, status, acted_on FROM reminders WHERE student_id=? ORDER BY send_at", (s["id"],))


@app.post("/api/reminders")
async def add_reminder(req: Request, s=Depends(consented)):
    b = await req.json()
    return {"id": reminders.add_custom(s["id"], b["text"], f"{b['date']}T{b.get('time', '09:00')}:00")}


@app.post("/api/reminders/{rid}/done")
def reminder_done(rid: int, s=Depends(me)):
    db.ex("UPDATE reminders SET acted_on=1 WHERE id=? AND student_id=?", (rid, s["id"]))
    return {"ok": True}


# ---------------- applications ----------------

@app.get("/api/applications")
def apps(s=Depends(consented)):
    return [r for r in db.q("SELECT * FROM applications WHERE student_id=? ORDER BY next_deadline IS NULL, next_deadline", (s["id"],))
            if r["exam_id"] not in catalog.EXCLUDED_EXAMS]


@app.post("/api/applications")
async def app_upsert(req: Request, s=Depends(consented)):
    b = await req.json()
    if b.get("target") in catalog.EXCLUDED_EXAMS or b.get("exam_id") in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    return tools.run("update_application", s["id"], b)


@app.delete("/api/applications/{aid}")
def app_delete(aid: int, s=Depends(consented)):
    db.ex("DELETE FROM applications WHERE id=? AND student_id=?", (aid, s["id"]))
    return {"ok": True}


# ---------------- documents ----------------

@app.get("/api/documents")
def docs(s=Depends(consented)):
    rows = db.q("SELECT id,doc_type,filename,size_bytes,width,height,name_on_doc,issue_date,expiry_date,issues,created_at FROM documents WHERE student_id=? ORDER BY id DESC", (s["id"],))
    return {"documents": [{**r, "issues": db.jload(r["issues"], [])} for r in rows], "checklist": documents.checklist(s)}


@app.post("/api/documents")
async def upload_doc(doc_type: str = Form(...), file: UploadFile = File(...), name_on_doc: str = Form(None),
                     dob_on_doc: str = Form(None), issue_date: str = Form(None), expiry_date: str = Form(None),
                     portal: str = Form(None), s=Depends(consented)):
    need_plan(s, "documents")
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "File too large (10 MB max)")
    res = documents.check(s, doc_type, raw, file.filename, file.content_type, name_on_doc or None, dob_on_doc or None,
                          issue_date or None, expiry_date or None, portal or None)
    did = documents.save(s, doc_type, raw, file.filename, file.content_type, res, dob_on_doc=dob_on_doc,
                         issue_date=issue_date or None, expiry_date=expiry_date or None)
    label = documents.DOC_TYPES.get(doc_type, (doc_type,))[0]
    for prefix, status, what in (("confirmation_", "submitted", "form confirmation page"), ("admit_", "admit_card", "admit card"), ("scorecard_", "result", "scorecard")):
        if doc_type.startswith(prefix):  # uploading the proof moves the application forward
            eid = doc_type[len(prefix):]
            if db.q1("SELECT 1 FROM exams WHERE id=?", (eid,)):
                cur = (db.q1("SELECT status FROM applications WHERE student_id=? AND exam_id=?", (s["id"], eid)) or {}).get("status")
                if features.STATUS_ORDER.index(status) > (features.STATUS_ORDER.index(cur) if cur in features.STATUS_ORDER else -1):
                    tools.run("update_application", s["id"], {"target": eid, "status": status})
                label = f"{_exam_label(eid)} {what}"
    readiness.activity(s["id"], f"Uploaded {label}" + (f" ({len(res['issues'])} thing(s) to fix)" if res["issues"] else " (checks passed)"), "docs", "document")
    return {"id": did, **res}


@app.get("/api/exam-hub/{exam_id}")
def get_exam_hub(exam_id: str, s=Depends(me)):
    """One page per exam: dates, eligibility, form, fee, admit card, exam, result, counselling, and the student's progress."""
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    out = features.exam_hub(s, exam_id)
    if not out:
        raise HTTPException(404, "Unknown exam")
    return out


@app.post("/api/exam-hub/{exam_id}/progress")
async def exam_progress(exam_id: str, req: Request, s=Depends(consented)):
    if exam_id in catalog.EXCLUDED_EXAMS:
        raise HTTPException(404, "This exam is outside Kite's career guidance.")
    b = await req.json()
    status = b.get("status")
    if status and status not in features.STATUS_ORDER:
        raise HTTPException(400, "Unknown status")
    if not db.q1("SELECT 1 FROM student_exams WHERE student_id=? AND exam_id=?", (s["id"], exam_id)):
        tools.run("add_exam", s["id"], {"exam_id": exam_id})
    args = {"target": exam_id}
    if status:
        args["status"] = status
    if b.get("application_no") is not None:
        args["application_no"] = str(b["application_no"]).strip()[:40]
    if b.get("fee_paid") is not None:
        args["fee_paid"] = 1 if b["fee_paid"] else 0
    result = {k: float(b[k]) for k in ("rank", "category_rank", "percentile", "score") if b.get(k) not in (None, "")}
    if result:  # the real result replaces every estimate
        sc = db.jload(s.get("scores"), {}) or {}
        sc[exam_id] = {**(sc.get(exam_id) or {}), **result}
        db.ex("UPDATE students SET scores=? WHERE id=?", (json.dumps(sc), s["id"]))
        args["status"] = status = status or "result"
    tools.run("update_application", s["id"], args)
    if status:
        words = {"form_started": "started the form", "submitted": "submitted the form", "admit_card": "downloaded the admit card",
                 "appeared": "wrote the exam", "result": "got the result", "offer": "got a seat offer", "accepted": "accepted a seat", "joined": "joined"}
        readiness.activity(s["id"], f"{_exam_label(exam_id)}: {words.get(status, status)}", "apply", "progress")
    _autopilot_after_change(s)
    return features.exam_hub(tools.get_student(s["id"]), exam_id)


def _autopilot_after_change(s):
    """Something important changed (a result, a mock, a document): let Autopilot act on it straight away."""
    if (db.jload(s.get("prefs"), {}) or {}).get("autopilot", True) is False:
        return
    try:
        from .agent import autopilot
        autopilot.run(s["id"])
    except Exception:
        log.exception("autopilot after change failed")


@app.get("/api/career-path/{path_id}")
def career_path(path_id: str):
    """Where a course could lead over the next 10 years from joining (public)."""
    out = careers.path_for(path_id)
    if not out:
        raise HTTPException(404, "Unknown course")
    path = catalog.DISCOVERY_PATH_BY_ID[path_id]
    exam_rows = {r["id"]: r for r in db.q("SELECT id, name, official_url, eligibility_summary FROM exams")}
    out["admissions"] = {
        "colleges": path["where"],
        "exams": [exam_rows[e] for e in path.get("exams", [])
                  if e in exam_rows and e not in catalog.EXCLUDED_EXAMS],
        "guidance": ("Review the linked official exam notice and each college's admissions page; requirements can vary by course."
                     if path.get("exams") else "No shared entrance exam is mapped. Check each college's official admissions process."),
    }
    return out


@app.get("/api/plan-b")
def get_plan_b(requested: int = 0, s=Depends(me)):
    """Suggest backup routes for a poor cut-off fit or whenever a student asks."""
    mock_count = db.q1("SELECT COUNT(*) n FROM mock_tests WHERE student_id=?", (s["id"],))["n"]
    review = flow.panel(s, "exams") if mock_count else None
    below_cutoffs = bool(review and review.get("cutoff_check", {}).get("status") == "below_cutoffs")
    out = backup.plan_b(s, requested=bool(requested) or below_cutoffs)
    if below_cutoffs:
        out["trigger"] = True
        out["reason"] = "Your mock score is below recent official cut-offs for the current course choices. Compare these additional routes before deciding what to do next."
        if review.get("alternative_courses"):
            out["other_paths"] = out.get("other_paths") or [
                {"id": c["id"], "name": c["name"], "field": c["field"], "duration": c["duration"], "careers": [],
                 "exams": [], "no_exam": False, "exam_sources": [], "because": [], "colleges": []}
                for c in review["alternative_courses"]
            ]
    out["requested"] = bool(requested)
    out["expert_available"] = experts.live()
    return out


@app.get("/api/flow")
def get_flow(s=Depends(me)):
    """The shared discovery-first dashboard roadmap, with sequentially unlocked steps."""
    return flow.compute(s)


@app.post("/api/flow/shortlist-ok")
def shortlist_ok(s=Depends(me)):
    """The student has finished shortlisting courses (they can add more any time): Kite builds the college list."""
    if not db.q1("SELECT 1 FROM shortlist WHERE student_id=?", (s["id"],)):
        raise HTTPException(400, "Shortlist at least one course first.")
    flow.confirm_shortlist(s)
    _autopilot_after_change(tools.get_student(s["id"]))
    return flow.compute(tools.get_student(s["id"]))


@app.post("/api/flow/colleges-ok")
def colleges_ok(s=Depends(me)):
    """The student has checked the college list Kite built: move on (Kite keeps updating it)."""
    flow.confirm_colleges(s)
    _autopilot_after_change(tools.get_student(s["id"]))
    return flow.compute(tools.get_student(s["id"]))


@app.post("/api/flow/skip/{step}")
def skip_flow(step: str, s=Depends(me)):
    flow.skip(s, step)
    return flow.compute(tools.get_student(s["id"]))


@app.get("/api/dashboard")
def dashboard(s=Depends(me)):
    """Headline numbers for the student's own dashboard."""
    today = dt.date.today()
    nxt = db.q1("""SELECT ev.title, ev.kind, COALESCE(ev.end_date, ev.date) d, ev.confirmed, e.name exam, e.id exam_id
                   FROM exam_events ev JOIN exams e ON e.id=ev.exam_id JOIN student_exams se ON se.exam_id=ev.exam_id AND se.student_id=?
                   WHERE COALESCE(ev.end_date, ev.date) >= ? AND ev.exam_id NOT IN (?,?,?) ORDER BY d LIMIT 1""",
                 (s["id"], today.isoformat(), *catalog.EXCLUDED_EXAMS))
    if nxt:
        nxt["days"] = (dt.date.fromisoformat(nxt["d"]) - today).days
        nxt["confirmed"] = bool(nxt["confirmed"])
    exams = db.q1("SELECT COUNT(*) n FROM student_exams WHERE student_id=? AND exam_id NOT IN (?,?,?)",
                  (s["id"], *catalog.EXCLUDED_EXAMS))["n"]
    saved = db.q1("""SELECT COUNT(*) n FROM saved_colleges sc JOIN courses c ON c.id=sc.course_id
                     WHERE sc.student_id=? AND (c.exam_id IS NULL OR c.exam_id NOT IN (?,?,?))""",
                  (s["id"], *catalog.EXCLUDED_EXAMS))["n"]
    shortlist = db.q1("SELECT COUNT(*) n FROM shortlist WHERE student_id=?", (s["id"],))["n"]
    return {"next": nxt, "exams": exams, "saved_colleges": saved, "shortlist": shortlist}


@app.get("/api/next-question")
def next_question(s=Depends(me)):
    """Kite asks one short question at a time instead of a long sign-up form."""
    return profiling.next_question(s)


@app.post("/api/answer")
async def answer_question(req: Request, s=Depends(me)):
    b = await req.json()
    try:
        if b.get("skip"):
            profiling.skip(s, b.get("key"))
        else:
            label = profiling.answer(s, b.get("key"), b.get("value"))
            readiness.activity(s["id"], f"Answered: {label}", "home", "profile")
            if b.get("key") in ("exams", "marks_12", "branches", "category", "domicile_state"):
                try:  # a new answer can unlock steps: let Autopilot act on it straight away
                    from .agent import autopilot
                    if (db.jload(s.get("prefs"), {}) or {}).get("autopilot", True):
                        autopilot.run(s["id"])
                except Exception:
                    log.exception("autopilot after answer failed")
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    return profiling.next_question(students.student_by_token(s["token"]) or tools.get_student(s["id"]))


@app.get("/api/vault")
def doc_vault(s=Depends(consented)):
    """The Documents tab: every document needed, mandatory or optional, status and the form deadline it's needed by."""
    return documents.vault(s)


@app.get("/api/form-details")
def get_form_details(s=Depends(me)):
    cur = autofill.form_details(s)
    return {"fields": [{"key": k, "label": label, "placeholder": ph, "value": cur.get(k, "")} for k, label, ph in autofill.FORM_DETAILS],
            "category": s.get("category") or "GEN", "pwd": bool(s.get("pwd")),
            "profile": {"name": s.get("name"), "dob": s.get("dob"), "gender": s.get("gender"), "category": s.get("category"),
                        "phone": s.get("phone"), "city": s.get("city"), "domicile_state": s.get("domicile_state"),
                        "marks_10": s.get("marks_10"), "marks_12": s.get("marks_12")}}


@app.post("/api/form-details")
async def save_form_details(req: Request, s=Depends(me)):
    b = await req.json()
    allowed = {k for k, *_ in autofill.FORM_DETAILS}
    clean = {k: str(v).strip()[:200] for k, v in (b or {}).items() if k in allowed and v is not None}
    if clean.get("pincode") and not re.fullmatch(r"\d{6}", clean["pincode"]):
        raise HTTPException(400, "PIN code should be 6 digits.")
    cols = {}
    if b.get("category") in ("GEN", "EWS", "OBC-NCL", "SC", "ST"):
        cols["category"] = b["category"]
    if b.get("pwd") in ("0", "1", 0, 1, True, False):
        cols["pwd"] = 1 if str(b["pwd"]) in ("1", "True") else 0
    tools.update_profile_fields(s["id"], {**cols, "prefs": {"form": {**autofill.form_details(s), **clean}}})
    readiness.activity(s["id"], "Updated your form details (used to fill every application)", "apply", "forms")
    return {"ok": True}


@app.get("/api/forms")
def my_forms(s=Depends(consented)):
    """Form filler: one card per tracked exam with answers ready, what's missing, documents and the deadline."""
    ids = [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))
           if r["exam_id"] not in catalog.EXCLUDED_EXAMS]
    forms = [f for f in (autofill.readiness(s, e) for e in ids) if f]
    forms.sort(key=lambda f: ((f["deadline"] or {}).get("date") or "9999"))
    return {"forms": forms, "universal": autofill.universal(s)["fields"]}


@app.get("/api/autofill/universal")
def autofill_universal(s=Depends(consented)):
    db.audit(f"student:{s['id']}", "autofill_prepared", {"portal": "universal"})
    return autofill.universal(s)


@app.get("/api/autofill/file/{doc_type}")
def autofill_file(doc_type: str, portal: str = None, s=Depends(consented)):
    """The student's latest upload of a document, resized to the portal's photo/signature rules where they exist."""
    d = db.q1("SELECT * FROM documents WHERE student_id=? AND doc_type=? ORDER BY id DESC LIMIT 1", (s["id"], doc_type))
    if not d:
        raise HTTPException(404, "Not uploaded yet")
    raw, mime = documents.decrypt_load(d["storage_path"]), d["mime"] or "application/octet-stream"
    spec_key = {"photo": "photo", "postcard_photo": "photo", "signature": "signature", "thumb": "signature"}.get(doc_type)
    exam = db.q1("SELECT photo_spec FROM exams WHERE id=?", (portal or "jee-main",)) if spec_key else None
    spec = (db.jload(exam["photo_spec"], {}) if exam else {}).get(spec_key) if spec_key else None
    name = d["filename"] or f"{doc_type}.jpg"
    if spec and doc_type in ("photo", "signature") and mime.startswith("image"):
        try:
            raw, mime, name = documents.resize_to_spec(raw, spec), "image/jpeg", f"{doc_type}.jpg"
        except Exception:
            pass
    return Response(raw, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/extension.zip")
def extension_zip():
    """The Kite Autofill browser extension, ready to load in Chrome (Developer mode -> Load unpacked)."""
    import io
    import zipfile
    root = os.path.join(os.path.dirname(os.path.dirname(__file__)), "extension")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(root)):
            if not fn.startswith("."):
                z.write(os.path.join(root, fn), f"kite-autofill/{fn}")
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="kite-autofill.zip"'})


@app.post("/api/documents/resize")
async def resize_doc(doc_type: str = Form(...), portal: str = Form("jee-main"), file: UploadFile = File(...), s=Depends(consented)):
    need_plan(s, "documents")
    exam = db.q1("SELECT photo_spec FROM exams WHERE id=?", (portal,))
    spec = (db.jload(exam["photo_spec"], {}) if exam else {}).get(doc_type)
    if not spec:
        raise HTTPException(400, "No spec for that document/portal")
    out = documents.resize_to_spec(await file.read(), spec)
    return Response(out, media_type="image/jpeg", headers={
        "Content-Disposition": f'attachment; filename="{doc_type}_{portal}.jpg"', "X-Size-KB": str(round(len(out) / 1024, 1))})


@app.post("/api/documents/{did}/fix")
def fix_doc(did: int, portal: str = None, s=Depends(consented)):
    """Resize an uploaded photo/signature to fit the strictest rules among the student's tracked forms, and save it as the new version."""
    d = db.q1("SELECT * FROM documents WHERE id=? AND student_id=?", (did, s["id"]))
    if not d or d["doc_type"] not in ("photo", "signature"):
        raise HTTPException(400, "Only photos and signatures can be resized")
    exams = [portal] if portal else [r["exam_id"] for r in db.q("SELECT exam_id FROM student_exams WHERE student_id=?", (s["id"],))] or ["jee-main"]
    specs = [(db.jload(r["photo_spec"], {}) or {}).get(d["doc_type"]) for r in db.q(
        f"SELECT photo_spec FROM exams WHERE id IN ({','.join('?' * len(exams))})", exams)]
    specs = [x for x in specs if x]
    if not specs:
        raise HTTPException(400, "No size rules known for your forms")
    spec = {"min_kb": max(x["min_kb"] for x in specs), "max_kb": min(x["max_kb"] for x in specs),
            "width": specs[0].get("width"), "height": specs[0].get("height"), "format": "JPEG"}
    out = documents.resize_to_spec(documents.decrypt_load(d["storage_path"]), spec)
    res = documents.check(s, d["doc_type"], out, f"{d['doc_type']}.jpg", "image/jpeg", portal=exams[0])
    new = documents.save(s, d["doc_type"], out, f"{d['doc_type']}_resized.jpg", "image/jpeg", res)
    readiness.activity(s["id"], f"Resized your {d['doc_type']} to {round(len(out) / 1024, 1)} KB for {len(exams)} form(s)", "docs", "document")
    return {"id": new, **res}


@app.get("/api/documents/{did}/download")
def download_doc(did: int, s=Depends(consented)):
    d = db.q1("SELECT * FROM documents WHERE id=? AND student_id=?", (did, s["id"]))
    if not d:
        raise HTTPException(404)
    return Response(documents.decrypt_load(d["storage_path"]), media_type=d["mime"] or "application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{d["filename"]}"'})


@app.delete("/api/documents/{did}")
def delete_doc(did: int, s=Depends(consented)):
    d = db.q1("SELECT * FROM documents WHERE id=? AND student_id=?", (did, s["id"]))
    if d:
        documents.remove_file(d["storage_path"])
        db.ex("DELETE FROM documents WHERE id=?", (did,))
    return {"ok": True}


# ---------------- forms & autofill ----------------

@app.get("/api/form-guide/{exam_id}")
def form_guide(exam_id: str, s=Depends(me)):
    out = tools.t_get_form_guide(s["id"], exam_id)
    if out.get("error"):
        raise HTTPException(404, out["error"])
    return out


@app.get("/api/portals")
def portals():
    return db.q("SELECT portal_id, name, url_pattern FROM portal_field_maps")


@app.get("/api/autofill/{portal_id}")
def get_autofill(portal_id: str, s=Depends(consented)):
    need_plan(s, "autofill")
    out = autofill.prepare(s, portal_id)
    if out.get("error"):
        raise HTTPException(404, out["error"])
    db.audit(f"student:{s['id']}", "autofill_prepared", {"portal": portal_id})
    return out


@app.post("/api/autofill/{portal_id}/used")
def autofill_used(portal_id: str, s=Depends(consented)):
    db.audit(f"student:{s['id']}", "autofill_used", {"portal": portal_id})
    tools.run("update_application", s["id"], {"target": portal_id, "status": "form_started"})
    return {"ok": True}


# ---------------- counselling & expert ----------------

@app.post("/api/counselling")
async def counselling_api(req: Request, s=Depends(consented)):
    need_plan(s, "counselling")
    b = await req.json()
    return tools.t_model_counselling(s["id"], b.get("route", "JoSAA"), b.get("preferences"), True)


@app.get("/api/choice-lists")
def choice_lists(s=Depends(consented)):
    rows = db.q("SELECT * FROM choice_lists WHERE student_id=? ORDER BY id DESC LIMIT 10", (s["id"],))
    return [{**r, "items": db.jload(r["items"], [])} for r in rows]


@app.get("/api/experts")
def experts_home(s=Depends(me)):
    """The expert desk: topics, Kite's checkpoints for this student, and their requests with replies."""
    return {"topics": [{"id": t[0], "icon": t[1], "title": t[2], "help": t[3]} for t in experts.TOPICS], "channels": experts.CHANNELS,
            "sla": experts.SLA, "checkpoints": experts.checkpoints(s), "requests": experts.my_requests(s), "has_phone": bool(s.get("phone")),
            "live": experts.live()}


@app.post("/api/experts/request")
async def experts_request(req: Request, s=Depends(me)):
    b = await req.json()
    try:
        tid = experts.create(s, b.get("topic"), b.get("message"), b.get("channel") or "kite", b.get("preferred_time"),
                             b.get("checkpoint"), b.get("choice_list_id"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    readiness.activity(s["id"], f"Asked a Kite counsellor: {experts.TOPIC.get(b.get('topic') or 'other', experts.TOPIC['other'])[2]}", "ask/expert", "expert")
    return {"ticket_id": tid, "sla": experts.SLA}


@app.post("/api/experts/{tid}/message")
async def experts_follow_up(tid: int, req: Request, s=Depends(me)):
    try:
        experts.follow_up(s, tid, (await req.json()).get("body"))
    except LookupError:
        raise HTTPException(404)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/expert")
async def expert_request(req: Request, s=Depends(consented)):
    b = await req.json()
    return tools.t_hand_to_expert(s["id"], b.get("reason", "student_request"), b.get("summary", ""), b.get("choice_list_id"))


@app.get("/api/expert")
def my_tickets(s=Depends(me)):
    return db.q("SELECT * FROM expert_tickets WHERE student_id=? ORDER BY id DESC", (s["id"],))


# ---------------- payments ----------------

@app.get("/api/plans")
def plans():
    if not payments.enabled():
        return {"plans": {}, "enabled": False}
    return {"plans": payments.PLANS, "test_mode": payments.test_mode(), "enabled": True}


@app.post("/api/payments/order")
async def pay_order(req: Request, s=Depends(me)):
    if not payments.enabled():
        raise HTTPException(404, "Kite is free right now.")
    b = await req.json()
    try:
        return payments.create_order(s["id"], b.get("plan"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except payments.CashfreeError as e:
        raise HTTPException(502, str(e))


@app.post("/api/payments/verify")
async def pay_verify(req: Request, s=Depends(me)):
    b = await req.json()
    try:
        return payments.verify_order(s["id"], b["order_id"])
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))
    except payments.CashfreeError as e:
        raise HTTPException(502, str(e))


@app.post("/webhook/cashfree")
async def cashfree_webhook(req: Request):
    raw_body = await req.body()
    try:
        return payments.process_webhook(
            raw_body,
            req.headers.get("x-webhook-timestamp"),
            req.headers.get("x-webhook-signature"),
            req.headers.get("x-idempotency-key"),
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------------- parent view ----------------

@app.get("/api/parent/{ptoken}")
def parent_view(ptoken: str):
    if not students.parent_features():
        raise HTTPException(404, "Parent view is switched off.")
    out = students.parent_summary(ptoken)
    if not out:
        raise HTTPException(404)
    return out


# ---------------- WhatsApp ----------------

@app.get("/webhook/whatsapp")
def wa_verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == os.environ.get("WHATSAPP_VERIFY_TOKEN", "kite-verify"):
        return PlainTextResponse(p.get("hub.challenge", ""))
    raise HTTPException(403)


def handle_inbound(phone, text):
    phone = whatsapp.normalise_phone(phone)
    s = db.q1("SELECT * FROM students WHERE phone=?", (phone,))
    if s is None:
        parent_of = db.q1("SELECT * FROM students WHERE parent_phone=?", (phone,)) if students.parent_features() else None
        if parent_of:
            if text.strip().upper() in ("YES", "AGREE", "हाँ", "हो") and parent_of["consent_status"] != "granted":
                students.grant_consent(parent_of["consent_token"], via="parent WhatsApp reply")
                return "✅ Thank you, consent recorded."
            reply = students.parent_summary(parent_of["parent_token"])["weekly_summary"]
            whatsapp.send(phone, reply, force=True)
            return reply
        s = students.create({}, phone=phone, channel="whatsapp")
        reply = whatsapp.prompt_for("consent_optin")
        whatsapp.send(phone, reply, force=True)
        return reply
    if text.strip().upper() == "START":
        db.ex("UPDATE students SET whatsapp_opt_in=1 WHERE id=?", (s["id"],))
    onboarding_reply = students.whatsapp_onboarding(s, text)
    if onboarding_reply is not None:
        whatsapp.send(phone, onboarding_reply, force=True)
        return onboarding_reply
    reply = agent.respond(s["id"], text, channel="whatsapp")["reply"]
    whatsapp.send(phone, reply, force=True)  # replying inside the 24h session window to a user-initiated message
    return reply


@app.post("/webhook/whatsapp")
async def wa_inbound(req: Request):
    payload = await req.json()
    for phone, text in whatsapp.parse_webhook(payload):
        handle_inbound(phone, text)
    return {"ok": True}


# ---------------- admin CMS, expert desk, simulator, metrics ----------------

@app.post("/api/admin/sim/whatsapp")
async def sim_whatsapp(req: Request, _=Depends(admin)):
    b = await req.json()
    return {"reply": handle_inbound(b["phone"], b["text"])}


@app.get("/api/admin/outbox")
def outbox(phone: str = None, _=Depends(admin)):
    if phone:
        return db.q("SELECT * FROM outbox WHERE phone=? ORDER BY id DESC LIMIT 100", (whatsapp.normalise_phone(phone),))
    return db.q("SELECT * FROM outbox ORDER BY id DESC LIMIT 100")


@app.get("/api/admin/changes")
def changes(status: str = "pending", _=Depends(admin)):
    rows = db.q("SELECT * FROM pending_changes WHERE status=? ORDER BY id DESC LIMIT 300", (status,))
    out = []
    for r in rows:
        r["payload"] = db.jload(r["payload"], {})
        if r["operation"] == "update" and r["record_id"]:
            pk = cms.PK.get(r["table_name"], "id")
            r["current"] = db.q1(f"SELECT * FROM {r['table_name']} WHERE {pk}=?", (r["record_id"],))
        out.append(r)
    return out


@app.post("/api/admin/changes")
async def propose_change(req: Request, _=Depends(admin)):
    b = await req.json()
    try:
        return {"id": cms.propose(b["table"], b["operation"], b["payload"], b.get("source_url"), b.get("proposed_by", "data-team"), b.get("record_id"))}
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))


@app.post("/api/admin/changes/{cid}/{decision}")
async def decide_change(cid: int, decision: str, req: Request, _=Depends(admin)):
    b = await req.json() if req.headers.get("content-type", "").startswith("application/json") else {}
    try:
        return cms.apply_change(cid, b.get("reviewer", "admin"), approve=(decision == "approve"), note=b.get("note"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/admin/table/{table}")
def admin_table(table: str, _=Depends(admin)):
    if table not in cms.ALLOWED_TABLES:
        raise HTTPException(404)
    return db.q(f"SELECT * FROM {table} LIMIT 1000")


@app.get("/api/admin/students")
def admin_students(_=Depends(admin)):
    return db.q("SELECT id,name,phone,class_level,stream,category,domicile_state,plan,consent_status,onboarding_step,created_at FROM students ORDER BY id DESC LIMIT 500")


@app.get("/api/admin/tickets")
def tickets(status: str = "open", _=Depends(admin)):
    rows = db.q("""SELECT t.*, s.name, s.plan, s.category, s.scores, s.domicile_state FROM expert_tickets t JOIN students s ON s.id=t.student_id
                   WHERE t.status=? ORDER BY CASE s.plan WHEN 'counselling_pro' THEN 0 ELSE 1 END, t.id""", (status,))
    for r in rows:
        if r["choice_list_id"]:
            cl = db.q1("SELECT * FROM choice_lists WHERE id=?", (r["choice_list_id"],))
            r["choice_list"] = {**cl, "items": db.jload(cl["items"], [])} if cl else None
        r["recent_messages"] = db.q("SELECT role, content FROM messages WHERE student_id=? ORDER BY id DESC LIMIT 6", (r["student_id"],))[::-1]
        r["thread"] = experts.thread(r["id"])
        r["context"] = db.jload(r.get("context"), {})
        r["phone"] = (db.q1("SELECT phone FROM students WHERE id=?", (r["student_id"],)) or {}).get("phone")
    return rows


@app.post("/api/admin/tickets/{tid}/reply")
async def ticket_reply(tid: int, req: Request, _=Depends(admin)):
    b = await req.json()
    t = db.q1("SELECT * FROM expert_tickets WHERE id=?", (tid,))
    if not t:
        raise HTTPException(404)
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.ex("UPDATE expert_tickets SET status='answered', expert_reply=?, answered_at=? WHERE id=?", (b["reply"], now, tid))
    db.ex("INSERT INTO expert_messages(ticket_id, sender, body) VALUES (?,?,?)", (tid, "expert", b["reply"]))
    readiness.activity(t["student_id"], "A Kite counsellor replied to your request", "ask/expert", "expert", actor="kite")
    if t["choice_list_id"]:
        db.ex("UPDATE choice_lists SET status='reviewed', expert_notes=? WHERE id=?", (b["reply"], t["choice_list_id"]))
    msg = f"👩‍🏫 Kite counsellor: {b['reply']}"
    db.ex("INSERT INTO messages(student_id, channel, role, content, sources) VALUES (?,?,?,?,?)",
          (t["student_id"], "expert", "assistant", msg, json.dumps({"agent": "human_expert"})))
    s = db.q1("SELECT phone FROM students WHERE id=?", (t["student_id"],))
    if s and s["phone"]:
        whatsapp.send(s["phone"], msg)
    db.audit("expert", "ticket_reply", {"ticket": tid})
    return {"ok": True}


@app.post("/api/admin/run/{job}")
def run_job(job: str, _=Depends(admin)):
    if job == "reminders":
        return {"sent": reminders.deliver_due()}
    if job == "weekly":
        return {"queued": reminders.queue_weekly_parent_summaries(), "sent": reminders.deliver_due()}
    if job == "import":
        from . import importer
        return importer.run(approve=False, who="admin-import")
    raise HTTPException(404)


@app.get("/api/admin/metrics")
def metrics(_=Depends(admin)):
    one = lambda sql: (db.q1(sql) or {}).get("n") or 0
    total = one("SELECT COUNT(*) n FROM students")
    onboarded = one("SELECT COUNT(*) n FROM students WHERE onboarding_step IS NULL AND class_level IS NOT NULL")
    sent = one("SELECT COUNT(*) n FROM reminders WHERE status='sent' AND kind='event'")
    acted = one("SELECT COUNT(*) n FROM reminders WHERE status='sent' AND kind='event' AND acted_on=1")
    paid = one("SELECT COUNT(*) n FROM students WHERE plan!='free'")
    return {
        "students": total, "onboarding_completion": round(onboarded / total, 3) if total else None,
        "consent_granted": one("SELECT COUNT(*) n FROM students WHERE consent_status='granted'"),
        "reminders_sent": sent, "reminders_acted_on_rate": round(acted / sent, 3) if sent else None,
        "autofill_uses": one("SELECT COUNT(*) n FROM audit_log WHERE action='autofill_used'"),
        "applications_submitted": one("SELECT COUNT(*) n FROM applications WHERE status IN ('submitted','admit_card','appeared','result','offer','accepted','joined')"),
        "free_to_paid": round(paid / total, 3) if total else None,
        "pending_data_changes": one("SELECT COUNT(*) n FROM pending_changes WHERE status='pending'"),
        "open_expert_tickets": one("SELECT COUNT(*) n FROM expert_tickets WHERE status='open'"),
        "sample_records_remaining": one("SELECT COUNT(*) n FROM exams WHERE is_sample=1") + one("SELECT COUNT(*) n FROM exam_events WHERE confirmed=0"),
        "llm": {"enabled": llm.available(), "fast_model": llm.fast_model(), "strong_model": llm.strong_model()},
        "whatsapp_live": whatsapp.configured(), "payments_test_mode": payments.test_mode(),
    }


@app.get("/api/admin/audit")
def audit_log(_=Depends(admin)):
    return db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")


@app.post("/api/leads")
async def create_lead(request: Request):
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown"))
    if not explore_leads.allow(ip):
        raise HTTPException(429, "Too many requests. Try again in a little while.")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Send a JSON body.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object.")
    try:
        return explore_leads.create(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/plan")
async def create_plan(request: Request):
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown"))
    if not explore_leads.allow_plan(ip):
        raise HTTPException(429, "Too many plans in a short time. Try again in a little while.")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Send a JSON body.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object.")
    try:
        return explore_leads.generate_plan(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/generate-plan")
async def create_roadmap(request: Request):
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown"))
    if not explore_leads.allow_plan(ip):
        raise HTTPException(429, "Too many plans in a short time. Try again in a little while.")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Send a JSON body.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object.")
    try:
        return explore_leads.generate_roadmap(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/leads/export")
def export_leads(_=Depends(admin)):
    body = explore_leads.export_csv()
    return Response(body, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=kite-leads.csv"})


@app.get("/api/health")
def health():
    db.q1("SELECT 1 AS ok")  # fails loudly if the database is unreachable
    return {"ok": True, "llm": llm.available(), "whatsapp": whatsapp.configured(), "email": accounts.email_configured()}


@app.get("/api/client-config", include_in_schema=False)
def client_config():
    """Public browser config: Supabase URL + anon/publishable key only. Never the secret key."""
    url, anon_key = supabase.public_configuration()
    return JSONResponse({"supabaseUrl": url, "supabaseAnonKey": anon_key},
                        headers={"Cache-Control": "no-store"})


# ---------------- static web app (PWA) ----------------

@app.get("/", include_in_schema=False)
def explore_page():
    return FileResponse(WEB / "explore.html")


# Multi-page zero-login explorer: each step has its own address and a smaller page.
EXPLORER_PAGES = {
    "quiz": "quiz.html",
    "paths": "paths.html",
    "stories": "stories.html",
    "plan": "plan.html",
    "coming-soon": "coming-soon.html",
}


def _explorer_page(filename):
    def endpoint():
        return FileResponse(WEB / filename)
    return endpoint


for _route, _file in EXPLORER_PAGES.items():
    app.add_api_route(f"/{_route}", _explorer_page(_file), include_in_schema=False, methods=["GET"])


# every page of the web app has its own address; the browser loads the same app and shows that page
def index():
    return FileResponse(WEB / "index.html")


PAGES = ["home", "explore", "colleges", "prep", "ask", "documents", "forms", "dates", "counselling", "me", "start", "login"]
for _p in PAGES:
    app.add_api_route(f"/{_p}", index, include_in_schema=False, methods=["GET"])


for _p in ("home", "explore", "prep", "forms", "dates", "counselling", "me", "ask"):
    app.add_api_route(f"/{_p}/{{section}}", index, include_in_schema=False, methods=["GET"])


@app.get("/exam/{exam_id}", include_in_schema=False)
def exam_page(exam_id: str):
    return FileResponse(WEB / "index.html")


@app.get("/phase1", include_in_schema=False)
@app.get("/phase1/{subpath:path}", include_in_schema=False)
def phase1_page(subpath: str = ""):
    # Serve actual static assets under /phase1/ when present (css, js, fonts)
    if subpath:
        candidate = (WEB / "phase1" / subpath).resolve()
        if str(candidate).startswith(str((WEB / "phase1").resolve())) and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(WEB / "phase1" / "index.html")


app.mount("/", StaticFiles(directory=str(WEB)), name="web")
