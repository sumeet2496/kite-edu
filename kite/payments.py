"""Cashfree checkout and payment confirmation for Kite plans."""
import base64
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from decimal import Decimal, InvalidOperation

from . import db, students

PLANS = {
    "free": {"name": "Free", "price_inr": 0, "features": ["Profile and route plan", "Master calendar", "WhatsApp reminders", "Ask Kite"]},
    "pro": {"name": "Pro", "price_inr": 1499, "features": ["Everything in Free", "Document checker and photo resizing", "Form guides and autofill", "Parent weekly updates"]},
    "counselling_pro": {"name": "Counselling Pro", "price_inr": 4999, "features": ["Everything in Pro", "Counselling modeller for JoSAA, CSAS, MCC, CAP", "Human counsellor review of your choice list", "Priority expert desk"]},
}

API_VERSION = "2026-01-01"


class CashfreeError(RuntimeError):
    pass


def _environment():
    environment = os.environ.get("CASHFREE_ENVIRONMENT", "sandbox").strip().lower()
    if environment not in {"sandbox", "production"}:
        raise CashfreeError("CASHFREE_ENVIRONMENT must be sandbox or production.")
    return environment


def _credentials():
    app_id = os.environ.get("CASHFREE_APP_ID", "").strip()
    secret = os.environ.get("CASHFREE_SECRET_KEY", "").strip()
    if not app_id or not secret:
        raise CashfreeError("Set CASHFREE_APP_ID and CASHFREE_SECRET_KEY in .env to enable Cashfree checkout.")
    return app_id, secret


def _base_url():
    return "https://sandbox.cashfree.com/pg" if _environment() == "sandbox" else "https://api.cashfree.com/pg"


def test_mode():
    return _environment() == "sandbox"


def _cashfree_request(path, *, method="GET", body=None, idempotency_key=None):
    app_id, secret = _credentials()
    payload = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
    headers = {
        "x-client-id": app_id,
        "x-client-secret": secret,
        "x-api-version": os.environ.get("CASHFREE_API_VERSION", "").strip() or API_VERSION,
        "Accept": "application/json",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["x-idempotency-key"] = idempotency_key
    request = urllib.request.Request(_base_url() + path, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read()
            return json.loads(data) if data else {}
    except urllib.error.HTTPError as error:
        raise CashfreeError(f"Cashfree request failed with HTTP {error.code}. Check the Cashfree credentials and configuration.") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise CashfreeError("Could not reach Cashfree. Check the network connection and try again.") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise CashfreeError("Cashfree returned an invalid response.") from error


def _phone_for_cashfree(phone):
    digits = "".join(char for char in (phone or "") if char.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) != 10:
        raise ValueError("Add a valid 10-digit mobile number to your Kite account before checkout.")
    return digits


def create_order(student_id, plan):
    if plan not in PLANS or plan == "free":
        raise ValueError("unknown or free plan")
    app_id, _ = _credentials()
    environment = _environment()
    student = db.q1("SELECT id, name, email, phone FROM students WHERE id=?", (student_id,))
    if not student:
        raise ValueError("student account not found")
    customer_phone = _phone_for_cashfree(student["phone"])
    order_id = f"kite_{student_id}_{uuid.uuid4().hex[:16]}"
    idempotency_key = str(uuid.uuid4())
    amount_paise = PLANS[plan]["price_inr"] * 100
    db.ex(
        """INSERT INTO payments(student_id, plan, amount_paise, order_id, status, provider, idempotency_key)
           VALUES (?,?,?,?,?,?,?)""",
        (student_id, plan, amount_paise, order_id, "creating", "cashfree", idempotency_key),
    )
    public_url = students.PUBLIC_URL().rstrip("/")
    name = re.sub(r"[^A-Za-z0-9 ]", "", student["name"] or "").strip()[:100]
    request_body = {
        "order_id": order_id,
        "order_amount": PLANS[plan]["price_inr"],
        "order_currency": "INR",
        "customer_details": {
            "customer_id": f"kite_{student_id}",
            "customer_phone": customer_phone,
        },
        "order_meta": {
            "return_url": public_url + "/me?cashfree_order_id={order_id}",
            "notify_url": public_url + "/webhook/cashfree",
        },
        "order_note": f"Kite {PLANS[plan]['name']} plan",
    }
    if name:
        request_body["customer_details"]["customer_name"] = name
    if student["email"]:
        request_body["customer_details"]["customer_email"] = student["email"]
    try:
        response = _cashfree_request(
            "/orders", method="POST", body=request_body, idempotency_key=idempotency_key
        )
    except CashfreeError:
        db.ex("UPDATE payments SET status='failed' WHERE order_id=? AND provider='cashfree'", (order_id,))
        raise
    session_id = response.get("payment_session_id")
    if response.get("order_id") != order_id or not session_id:
        db.ex("UPDATE payments SET status='failed' WHERE order_id=? AND provider='cashfree'", (order_id,))
        raise CashfreeError("Cashfree did not return a payment session. No payment was started.")
    db.ex(
        "UPDATE payments SET payment_session_id=?, status='created' WHERE order_id=? AND provider='cashfree'",
        (session_id, order_id),
    )
    return {
        "order_id": order_id,
        "payment_session_id": session_id,
        "amount": amount_paise,
        "currency": "INR",
        "environment": environment,
        "test_mode": environment == "sandbox",
        "plan": plan,
        "name": "Kite",
        "description": PLANS[plan]["name"],
    }


def _amount_paise(value):
    try:
        amount = Decimal(str(value)) * 100
        if amount != amount.to_integral_value():
            raise ValueError
        return int(amount)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Cashfree payment amount is invalid.") from None


def _activate_paid_order(order_id, payment_id=None):
    with db.tx() as connection:
        row = connection.execute(
            "SELECT * FROM payments WHERE order_id=? AND provider='cashfree'", (order_id,)
        ).fetchone()
        if not row:
            raise ValueError("unknown Cashfree order")
        was_paid = row["status"] == "paid"
        connection.execute(
            "UPDATE payments SET status='paid', payment_id=COALESCE(payment_id, ?) WHERE id=?",
            (payment_id, row["id"]),
        )
        if not was_paid:
            connection.execute("UPDATE students SET plan=? WHERE id=?", (row["plan"], row["student_id"]))
            connection.execute(
                "INSERT INTO audit_log(actor, action, detail) VALUES (?,?,?)",
                (f"student:{row['student_id']}", "plan_activated",
                 json.dumps({"plan": row["plan"], "order": order_id, "provider": "cashfree"})),
            )
        return row["plan"]


def verify_order(student_id, order_id):
    payment = db.q1(
        "SELECT * FROM payments WHERE order_id=? AND student_id=? AND provider='cashfree'",
        (order_id, student_id),
    )
    if not payment:
        raise ValueError("unknown Cashfree order")
    if payment["status"] == "paid":
        return {"status": "PAID", "plan": payment["plan"]}
    order = _cashfree_request("/orders/" + urllib.parse.quote(order_id, safe=""))
    if order.get("order_id") != order_id:
        raise CashfreeError("Cashfree returned a different order than requested.")
    status = str(order.get("order_status") or "").upper()
    if status == "PAID":
        if order.get("order_currency") != "INR" or _amount_paise(order.get("order_amount")) != payment["amount_paise"]:
            raise ValueError("Cashfree order amount or currency does not match the Kite order.")
        plan = _activate_paid_order(order_id)
        return {"status": "PAID", "plan": plan}
    return {"status": status or "PENDING", "plan": None}


def verify_webhook_signature(raw_body, timestamp, signature):
    secret = os.environ.get("CASHFREE_WEBHOOK_SECRET", "").strip() or os.environ.get("CASHFREE_SECRET_KEY", "").strip()
    if not secret or not timestamp or not signature:
        return False
    expected = base64.b64encode(
        hmac.new(secret.encode(), timestamp.encode() + raw_body, hashlib.sha256).digest()
    ).decode()
    return hmac.compare_digest(expected, signature)


def process_webhook(raw_body, timestamp, signature, idempotency_key=None):
    if not verify_webhook_signature(raw_body, timestamp, signature):
        raise ValueError("Invalid Cashfree webhook signature.")
    try:
        event = json.loads(raw_body)
        event_type = event["type"]
        order = event["data"]["order"]
        payment = event["data"]["payment"]
        order_id = str(order["order_id"])
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ValueError("Invalid Cashfree webhook payload.") from error
    if event_type not in {"PAYMENT_SUCCESS_WEBHOOK", "PAYMENT_FAILED_WEBHOOK", "PAYMENT_USER_DROPPED_WEBHOOK"}:
        return {"accepted": True, "ignored": True}
    if order.get("order_currency") != "INR" or payment.get("payment_currency") != "INR":
        raise ValueError("Cashfree webhook currency does not match the Kite order.")
    if _amount_paise(order.get("order_amount")) != _amount_paise(payment.get("payment_amount")):
        raise ValueError("Cashfree webhook order and payment amounts do not match.")
    event_payment_status = str(payment.get("payment_status") or "").upper()
    if event_type == "PAYMENT_SUCCESS_WEBHOOK" and event_payment_status != "SUCCESS":
        raise ValueError("Cashfree success event does not contain a successful payment.")
    if event_type == "PAYMENT_FAILED_WEBHOOK" and event_payment_status != "FAILED":
        raise ValueError("Cashfree failure event has an unexpected payment status.")
    if event_type == "PAYMENT_USER_DROPPED_WEBHOOK" and event_payment_status != "USER_DROPPED":
        raise ValueError("Cashfree dropped event has an unexpected payment status.")

    event_key = (idempotency_key or "").strip() or hashlib.sha256(raw_body).hexdigest()
    with db.tx() as connection:
        inserted = connection.execute(
            """INSERT OR IGNORE INTO cashfree_webhook_events(idempotency_key, order_id, event_type)
               VALUES (?,?,?)""",
            (event_key, order_id, event_type),
        ).rowcount
        if not inserted:
            return {"accepted": True, "duplicate": True}
        row = connection.execute(
            "SELECT * FROM payments WHERE order_id=? AND provider='cashfree'", (order_id,)
        ).fetchone()
        if not row:
            raise ValueError("unknown Cashfree order")
        expected_amount = row["amount_paise"]
        if _amount_paise(order.get("order_amount")) != expected_amount:
            raise ValueError("Cashfree webhook amount does not match the Kite order.")
        if event_type == "PAYMENT_SUCCESS_WEBHOOK":
            was_paid = row["status"] == "paid"
            connection.execute(
                "UPDATE payments SET status='paid', payment_id=COALESCE(payment_id, ?) WHERE id=?",
                (str(payment.get("cf_payment_id") or "") or None, row["id"]),
            )
            if not was_paid:
                connection.execute("UPDATE students SET plan=? WHERE id=?", (row["plan"], row["student_id"]))
                connection.execute(
                    "INSERT INTO audit_log(actor, action, detail) VALUES (?,?,?)",
                    (f"student:{row['student_id']}", "plan_activated",
                     json.dumps({"plan": row["plan"], "order": order_id, "provider": "cashfree"})),
                )
        elif row["status"] not in {"paid", "failed"}:
            connection.execute("UPDATE payments SET status='failed' WHERE id=?", (row["id"],))
    return {"accepted": True, "duplicate": False}


def enabled():
    """Paid plans remain off until KITE_PAYMENTS=on."""
    return os.environ.get("KITE_PAYMENTS", "off").strip().lower() == "on"


def plan_allows(student, feature):
    need = {"documents": "pro", "autofill": "pro", "counselling": "counselling_pro", "expert_review": "counselling_pro"}
    rank = {"free": 0, "pro": 1, "counselling_pro": 2}
    if not enabled() or os.environ.get("KITE_UNLOCK_ALL") == "1":
        return True
    return rank.get(student.get("plan") or "free", 0) >= rank[need.get(feature, "free")]
