"""Server-side Supabase Auth and student-profile adapter.

The SQLite profile mirror keeps existing Kite features working during migration;
Supabase Auth and student_profiles are authoritative for new credentials and
the onboarding profile when KITE_AUTH_BACKEND=supabase.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request


class SupabaseError(RuntimeError):
    pass


def enabled():
    return os.environ.get("KITE_AUTH_BACKEND", "sqlite").strip().lower() == "supabase"


def configuration():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY") or "").strip()
    secret = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    return url, key, secret


def configured(require_secret=False):
    url, key, secret = configuration()
    return bool(_valid_url(url) and key
                and (secret or not require_secret))


def _valid_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query
                or parsed.fragment or parsed.path not in ("", "/")):
            return False
        if parsed.scheme == "https":
            return True
        return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    except ValueError:
        return False


def public_configuration():
    """Return (url, anon/publishable key) that is safe to send to a browser, or ("", "")."""
    url, key, _ = configuration()
    if not url or not key or not _valid_url(url):
        return "", ""
    return url, key


def require_config(require_secret=False):
    url, key, secret = configuration()
    missing = []
    if not url:
        missing.append("SUPABASE_URL")
    if not key:
        missing.append("SUPABASE_PUBLISHABLE_KEY (or SUPABASE_ANON_KEY)")
    if require_secret and not secret:
        missing.append("SUPABASE_SECRET_KEY")
    if missing:
        raise SupabaseError("Supabase is enabled but not configured. Set " + ", ".join(missing) + " in .env.")
    if not _valid_url(url):
        raise SupabaseError("SUPABASE_URL must be an https URL (localhost is allowed for development).")
    return url, key, secret


def _request(path, *, method="GET", body=None, token=None, key=None, prefer=None):
    url, publishable, _ = require_config()
    headers = {
        "apikey": key or publishable,
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request(
        url + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            data = response.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read())
        except (ValueError, OSError):
            payload = {}
        detail = payload.get("msg") or payload.get("message") or payload.get("error_description") or payload.get("error")
        if error.code == 400 and isinstance(detail, str) and "already registered" in detail.lower():
            raise SupabaseError("An account with this email or mobile number already exists. Log in instead.") from error
        if error.code in (400, 401, 403) and detail:
            raise SupabaseError(str(detail)) from error
        raise SupabaseError(f"Supabase request failed with HTTP {error.code}. Check the project URL and server configuration.") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise SupabaseError("Could not reach Supabase. Check the project URL and network connection.") from error


def sign_up(identifier_kind, identifier, password, metadata=None):
    payload = {"password": password, "data": metadata or {}}
    payload[identifier_kind] = identifier
    return _request("/auth/v1/signup", method="POST", body=payload)


def sign_in(identifier_kind, identifier, password):
    payload = {"password": password, identifier_kind: identifier}
    return _request("/auth/v1/token?grant_type=password", method="POST", body=payload)


def user_for_token(access_token):
    if not access_token:
        return None
    try:
        return _request("/auth/v1/user", token=access_token)
    except SupabaseError as error:
        if any(part in str(error).lower() for part in ("invalid jwt", "invalid token", "expired", "not authenticated")):
            return None
        raise


def refresh_session(refresh_token):
    if not refresh_token:
        return None
    try:
        return _request("/auth/v1/token?grant_type=refresh_token", method="POST",
                        body={"refresh_token": refresh_token})
    except SupabaseError as error:
        if any(part in str(error).lower() for part in ("invalid refresh token", "refresh token not found", "expired")):
            return None
        raise


def sign_out(access_token, *, global_scope=False):
    if not access_token:
        return
    scope = "global" if global_scope else "local"
    _request("/auth/v1/logout?" + urllib.parse.urlencode({"scope": scope}),
             method="POST", token=access_token)


def upsert_student_profile(user_id, profile_data):
    _, _, secret = require_config(require_secret=True)
    return _request(
        "/rest/v1/student_profiles?on_conflict=user_id",
        method="POST",
        body={"user_id": user_id, **profile_data},
        key=secret,
        prefer="resolution=merge-duplicates,return=minimal",
    )


def update_profile(user_id, display_name):
    _, _, secret = require_config(require_secret=True)
    return _request(
        "/rest/v1/profiles?id=eq." + urllib.parse.quote(user_id, safe=""),
        method="PATCH",
        body={"display_name": display_name},
        key=secret,
        prefer="return=minimal",
    )


def update_student_profile(user_id, profile_data):
    _, _, secret = require_config(require_secret=True)
    return _request(
        "/rest/v1/student_profiles?user_id=eq." + urllib.parse.quote(user_id, safe=""),
        method="PATCH",
        body=profile_data,
        key=secret,
        prefer="return=minimal",
    )


def request_password_reset(identifier, public_url):
    require_config()
    payload = {"email": identifier, "redirect_to": public_url.rstrip("/") + "/#supabase-reset"}
    _request("/auth/v1/recover", method="POST", body=payload)


def update_password(access_token, password):
    return _request("/auth/v1/user", method="PUT", body={"password": password}, token=access_token)
