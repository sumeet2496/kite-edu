"""Payments via Razorpay: Free, Pro and Counselling Pro. Without RAZORPAY_KEY_ID /
RAZORPAY_KEY_SECRET the app runs in test mode (orders are simulated and marked test)."""
import base64
import hashlib
import hmac
import json
import os
import urllib.request
import uuid

from . import db

PLANS = {
    "free": {"name": "Free", "price_inr": 0, "features": ["Profile and route plan", "Master calendar", "WhatsApp reminders", "Ask Kite"]},
    "pro": {"name": "Pro", "price_inr": 1499, "features": ["Everything in Free", "Document checker and photo resizing", "Form guides and autofill", "Essay and interview coach", "Parent weekly updates"]},
    "counselling_pro": {"name": "Counselling Pro", "price_inr": 4999, "features": ["Everything in Pro", "Counselling modeller for JoSAA, CSAS, MCC, CAP", "Human counsellor review of your choice list", "Priority expert desk"]},
}


def _keys():
    return os.environ.get("RAZORPAY_KEY_ID"), os.environ.get("RAZORPAY_KEY_SECRET")


def test_mode():
    k, s = _keys()
    return not (k and s)


def create_order(student_id, plan):
    if plan not in PLANS or plan == "free":
        raise ValueError("unknown or free plan")
    amount = PLANS[plan]["price_inr"] * 100
    receipt = f"kite_{student_id}_{uuid.uuid4().hex[:8]}"
    if test_mode():
        order_id = "order_test_" + uuid.uuid4().hex[:14]
    else:
        k, s = _keys()
        req = urllib.request.Request("https://api.razorpay.com/v1/orders", method="POST",
                                     data=json.dumps({"amount": amount, "currency": "INR", "receipt": receipt,
                                                      "notes": {"plan": plan}}).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Basic " + base64.b64encode(f"{k}:{s}".encode()).decode()})
        with urllib.request.urlopen(req, timeout=15) as r:
            order_id = json.loads(r.read())["id"]
    db.ex("INSERT INTO payments(student_id, plan, amount_paise, order_id) VALUES (?,?,?,?)", (student_id, plan, amount, order_id))
    return {"order_id": order_id, "amount": amount, "currency": "INR", "key_id": _keys()[0], "test_mode": test_mode(),
            "plan": plan, "name": "Kite", "description": PLANS[plan]["name"]}


def verify_and_activate(order_id, payment_id, signature):
    pay = db.q1("SELECT * FROM payments WHERE order_id=?", (order_id,))
    if not pay:
        raise ValueError("unknown order")
    if test_mode():
        ok = signature == "test_signature"
    else:
        expected = hmac.new(_keys()[1].encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
        ok = hmac.compare_digest(expected, signature or "")
    if not ok:
        db.ex("UPDATE payments SET status='failed' WHERE order_id=?", (order_id,))
        raise ValueError("signature mismatch")
    db.ex("UPDATE payments SET status='paid', payment_id=? WHERE order_id=?", (payment_id, order_id))
    db.ex("UPDATE students SET plan=? WHERE id=?", (pay["plan"], pay["student_id"]))
    db.audit(f"student:{pay['student_id']}", "plan_activated", {"plan": pay["plan"], "order": order_id})
    return pay["plan"]


def enabled():
    """Paid plans are off until KITE_PAYMENTS=on: every feature is free for every student."""
    return os.environ.get("KITE_PAYMENTS", "off") == "on"


def plan_allows(student, feature):
    need = {"documents": "pro", "autofill": "pro", "coach": "pro", "counselling": "counselling_pro", "expert_review": "counselling_pro"}
    rank = {"free": 0, "pro": 1, "counselling_pro": 2}
    if not enabled() or os.environ.get("KITE_UNLOCK_ALL") == "1":
        return True
    return rank.get(student.get("plan") or "free", 0) >= rank[need.get(feature, "free")]
