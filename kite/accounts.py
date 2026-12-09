"""Student accounts: email or phone + password, expiring login sessions, password reset.

- Passwords are stored only as salted scrypt hashes.
- Session tokens are random; only their SHA-256 hash is stored, so a copied database can't log anyone in.
- The older permanent student token still works for the calendar feed, the autofill extension and
  WhatsApp links, so nothing that already works breaks.
"""
import datetime as dt
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import threading
import time
from email.message import EmailMessage

from . import db, whatsapp

SESSION_DAYS = int(os.environ.get("KITE_SESSION_DAYS", "60"))
RESET_MINUTES = 30
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)

_attempts, _alock = {}, threading.Lock()


class AuthError(ValueError):
    pass


# ---------- helpers ----------

def _now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def hash_password(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(pw, stored):
    try:
        _, salt, h = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, AttributeError):
        return False


def normalise_identifier(ident):
    """Returns ('email', value) or ('phone', value)."""
    ident = (ident or "").strip()
    if "@" in ident:
        if not EMAIL_RE.match(ident):
            raise AuthError("That email address doesn't look right.")
        return "email", ident.lower()
    phone = whatsapp.normalise_phone(ident)
    if not phone or not re.fullmatch(r"\d{10,15}", phone):
        raise AuthError("Enter an email address or a 10-digit mobile number.")
    return "phone", phone


def _check_password_rules(pw):
    if not pw or len(pw) < 8:
        raise AuthError("Use at least 8 characters for your password.")
    if len(pw) > 200:
        raise AuthError("That password is too long.")


def _throttle(key):
    """At most 8 failed attempts per identifier/IP in 15 minutes."""
    with _alock:
        now = time.time()
        hits = [t for t in _attempts.get(key, []) if now - t < 900]
        _attempts[key] = hits
        if len(hits) >= 8:
            raise AuthError("Too many attempts. Please wait 15 minutes and try again.")


def _fail(key):
    with _alock:
        _attempts.setdefault(key, []).append(time.time())


# ---------- sessions ----------

def new_session(student_id, user_agent=None):
    tok = "s_" + secrets.token_urlsafe(32)
    db.ex("INSERT INTO sessions(token_hash, student_id, expires_at, user_agent) VALUES (?,?,?,?)",
          (_sha(tok), student_id, (_now() + dt.timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds"), (user_agent or "")[:200]))
    return tok


def student_for_session(tok):
    if not tok or not tok.startswith("s_"):
        return None
    row = db.q1("""SELECT s.*, se.id AS _sid, se.expires_at AS _exp FROM sessions se JOIN students s ON s.id=se.student_id
                   WHERE se.token_hash=?""", (_sha(tok),))
    if not row:
        return None
    if row["_exp"] < _now().isoformat(timespec="seconds"):
        db.ex("DELETE FROM sessions WHERE id=?", (row["_sid"],))
        return None
    db.ex("UPDATE sessions SET last_seen=CURRENT_TIMESTAMP WHERE id=?", (row["_sid"],))
    row.pop("_sid"), row.pop("_exp")
    return row


def end_session(tok):
    if tok and tok.startswith("s_"):
        db.ex("DELETE FROM sessions WHERE token_hash=?", (_sha(tok),))


def end_all_sessions(student_id, keep=None):
    if keep:
        db.ex("DELETE FROM sessions WHERE student_id=? AND token_hash!=?", (student_id, _sha(keep)))
    else:
        db.ex("DELETE FROM sessions WHERE student_id=?", (student_id,))


# ---------- account actions ----------

def set_credentials(student_id, identifier, password):
    """Attach an email/phone + password to a student (at sign-up, or later from the Me tab)."""
    kind, val = normalise_identifier(identifier)
    _check_password_rules(password)
    other = db.q1(f"SELECT id FROM students WHERE {kind}=? AND id!=?", (val, student_id))
    if other:
        raise AuthError(f"An account with this {'email' if kind == 'email' else 'mobile number'} already exists. Log in instead.")
    db.ex(f"UPDATE students SET {kind}=?, password_hash=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (val, hash_password(password), student_id))
    db.audit(f"student:{student_id}", "credentials_set", {"kind": kind})
    return kind, val


def login(identifier, password, ip=None, user_agent=None):
    kind, val = normalise_identifier(identifier)
    for key in (f"id:{val}", f"ip:{ip}"):
        _throttle(key)
    s = db.q1(f"SELECT * FROM students WHERE {kind}=?", (val,))
    if not s or not s.get("password_hash") or not check_password(password or "", s["password_hash"]):
        _fail(f"id:{val}"), _fail(f"ip:{ip}")
        raise AuthError("That email/number and password don't match.")
    db.audit(f"student:{s['id']}", "login", {"ip": ip})
    return s, new_session(s["id"], user_agent)


def change_password(student_id, old, new, keep_session=None):
    s = db.q1("SELECT password_hash FROM students WHERE id=?", (student_id,))
    if s and s["password_hash"] and not check_password(old or "", s["password_hash"]):
        raise AuthError("Your current password isn't right.")
    _check_password_rules(new)
    db.ex("UPDATE students SET password_hash=? WHERE id=?", (hash_password(new), student_id))
    end_all_sessions(student_id, keep=keep_session)  # log out other devices


def request_reset(identifier, public_url):
    """Sends a reset link by email (SMTP) or WhatsApp. Always answers the same way, so it can't be used
    to find out who has an account."""
    try:
        kind, val = normalise_identifier(identifier)
    except AuthError:
        return
    _throttle(f"reset:{val}")
    _fail(f"reset:{val}")
    s = db.q1(f"SELECT id, name, email, phone FROM students WHERE {kind}=? AND password_hash IS NOT NULL", (val,))
    if not s:
        return
    tok = secrets.token_urlsafe(32)
    db.ex("INSERT INTO password_resets(token_hash, student_id, expires_at) VALUES (?,?,?)",
          (_sha(tok), s["id"], (_now() + dt.timedelta(minutes=RESET_MINUTES)).isoformat(timespec="seconds")))
    link = f"{public_url}/#reset={tok}"
    text = (f"Hi {(s['name'] or '').split(' ')[0] or 'there'}, use this link within {RESET_MINUTES} minutes to set a new Kite password:\n{link}\n\n"
            "If you didn't ask for this, ignore this message; your password stays the same.")
    if kind == "email":
        send_email(s["email"], "Reset your Kite password", text)
    else:
        whatsapp.send(s["phone"], text, force=True)
    db.audit(f"student:{s['id']}", "reset_requested", {"via": kind})


def reset_password(tok, new, user_agent=None):
    _check_password_rules(new)
    row = db.q1("SELECT * FROM password_resets WHERE token_hash=? AND used_at IS NULL", (_sha(tok or ""),))
    if not row or row["expires_at"] < _now().isoformat(timespec="seconds"):
        raise AuthError("This reset link has expired. Ask for a new one.")
    db.ex("UPDATE password_resets SET used_at=CURRENT_TIMESTAMP WHERE id=?", (row["id"],))
    db.ex("UPDATE students SET password_hash=? WHERE id=?", (hash_password(new), row["student_id"]))
    end_all_sessions(row["student_id"])
    db.audit(f"student:{row['student_id']}", "password_reset", {})
    return new_session(row["student_id"], user_agent)


# ---------- email ----------

def email_configured():
    return bool(os.environ.get("KITE_SMTP_HOST"))


def send_email(to, subject, body):
    """SMTP via env: KITE_SMTP_HOST, KITE_SMTP_PORT (587), KITE_SMTP_USER, KITE_SMTP_PASSWORD, KITE_MAIL_FROM.
    Without SMTP (local development) the message is written to the server log instead."""
    if not email_configured():
        print(f"[kite email, SMTP not configured] to={to} subject={subject}\n{body}", flush=True)
        return False
    msg = EmailMessage()
    msg["From"] = os.environ.get("KITE_MAIL_FROM", os.environ.get("KITE_SMTP_USER", "kite@localhost"))
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    with smtplib.SMTP(os.environ["KITE_SMTP_HOST"], int(os.environ.get("KITE_SMTP_PORT", "587")), timeout=20) as s:
        s.starttls()
        if os.environ.get("KITE_SMTP_USER"):
            s.login(os.environ["KITE_SMTP_USER"], os.environ.get("KITE_SMTP_PASSWORD", ""))
        s.send_message(msg)
    return True
