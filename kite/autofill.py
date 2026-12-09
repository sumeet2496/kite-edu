"""Form autofill: maps the profile onto each portal's fields (field maps built by the
data team). The Chrome extension fills these in the student's own browser while they
watch. It never submits, never fills passwords, OTPs or captchas, and Kite never stores
portal passwords."""
import datetime as dt

from . import db

NEVER_FILL = ("password", "otp", "captcha", "pin", "cvv", "card")
GENDER = {"M": "Male", "F": "Female", "T": "Transgender", "O": "Third Gender"}
CATEGORY_NTA = {"GEN": "General", "EWS": "General-EWS", "OBC-NCL": "OBC-NCL", "SC": "SC", "ST": "ST"}


def transform(value, how):
    if value in (None, ""):
        return None
    if how == "upper":
        return str(value).upper()
    if how == "dd/mm/yyyy":
        try:
            return dt.date.fromisoformat(value).strftime("%d/%m/%Y")
        except ValueError:
            return value
    if how == "gender_word":
        return GENDER.get(value, value)
    if how == "category_nta":
        return CATEGORY_NTA.get(value, value)
    if how == "last10":
        return str(value)[-10:]
    return value


def prepare(student, portal_id):
    fm = db.q1("SELECT * FROM portal_field_maps WHERE portal_id=?", (portal_id,))
    if not fm:
        return {"error": f"No field map for {portal_id} yet. The data team builds one before each form opens."}
    if student.get("consent_status") != "granted":
        return {"error": "Parent consent is pending; autofill is available after consent."}
    fields, missing = [], []
    for f in db.jload(fm["fields"], []):
        if any(w in (f.get("label", "") + f.get("selector", "")).lower() for w in NEVER_FILL):
            continue
        v = transform(student.get(f["profile_field"]), f.get("transform"))
        if v is None:
            missing.append(f["label"])
        fields.append({**f, "value": v})
    return {"portal_id": portal_id, "portal": fm["name"], "host": fm["url_pattern"], "fields": fields,
            "missing_in_profile": missing,
            "rules": "Fills in your own browser while you watch. You enter OTPs, solve captchas, pay fees and accept declarations yourself. Check every field before submitting."}
