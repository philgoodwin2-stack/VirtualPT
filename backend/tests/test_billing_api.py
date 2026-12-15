# Subscription/billing API tests: trial, expired (402), free access, checkout validation, payment status ownership, webhook signature
import os
import sys
import pytest
import requests
from datetime import datetime, timezone, timedelta
from pathlib import Path
from dotenv import dotenv_values
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).parent))
import clerk_helper as ch

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
_ENV = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
ORIGIN = BASE_URL


def _db():
    return MongoClient(_ENV["MONGO_URL"])[_ENV["DB_NAME"]]


@pytest.fixture(scope="module")
def users():
    ids = {}
    for tag in ("ba", "bb", "bf"):
        uid, _ = ch.create_user(tag)
        ids[tag] = (uid, ch.session_token(uid))
    yield ids
    db = _db()
    for uid, _ in ids.values():
        db.exercises.delete_many({"user_id": uid})
        db.payment_transactions.delete_many({"user_id": uid})
        db.subscriptions.delete_many({"user_id": uid})
        db.users.delete_many({"user_id": uid})
        ch.delete_user(uid)


def _c(tok):
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {tok}"
    return s


# --- auth
def test_billing_status_requires_auth():
    assert requests.get(f"{API}/billing/status", timeout=20).status_code == 401
    assert requests.get(f"{API}/exercises", timeout=20).status_code == 401


# --- trial
def test_new_user_trial(users):
    r = _c(users["ba"][1]).get(f"{API}/billing/status", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["reason"] == "trial" and d["access"] is True and d["trial_days"] == 14
    ends = datetime.fromisoformat(d["trial_ends_at"])
    delta = ends - datetime.now(timezone.utc)
    assert timedelta(days=13, hours=23) < delta <= timedelta(days=14)
    assert _c(users["ba"][1]).get(f"{API}/exercises", timeout=30).status_code == 200


# --- checkout validation
def test_checkout_unknown_plan(users):
    r = _c(users["ba"][1]).post(f"{API}/billing/checkout", json={"lookup_key": "bogus", "origin_url": ORIGIN}, timeout=30)
    assert r.status_code == 400 and "Unknown plan" in r.text


def test_checkout_creates_stripe_session_and_status_ownership(users):
    ca, cb = _c(users["ba"][1]), _c(users["bb"][1])
    cb.get(f"{API}/billing/status", timeout=30)
    for key in ("vpt_monthly", "vpt_yearly"):
        r = ca.post(f"{API}/billing/checkout", json={"lookup_key": key, "origin_url": ORIGIN}, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        assert "checkout.stripe.com" in d["checkout_url"]
        assert d["session_id"].startswith("cs_")
        tx = _db().payment_transactions.find_one({"session_id": d["session_id"]})
        assert tx["user_id"] == users["ba"][0] and tx["lookup_key"] == key
        assert tx["amount"] == (1.0 if key == "vpt_monthly" else 10.0) and tx["currency"] == "gbp"
        own = ca.get(f"{API}/payments/status/{d['session_id']}", timeout=30)
        assert own.status_code == 200 and own.json()["payment_status"] == "pending"
        other = cb.get(f"{API}/payments/status/{d['session_id']}", timeout=30)
        assert other.status_code == 404
    assert ca.get(f"{API}/payments/status/cs_test_doesnotexist", timeout=30).status_code == 404


def test_portal_without_customer(users):
    r = _c(users["bb"][1]).post(f"{API}/billing/portal", json={"origin_url": ORIGIN}, timeout=30)
    assert r.status_code == 400


# --- expired trial
def test_expired_trial_blocks(users):
    uid, tok = users["bb"]
    c = _c(tok)
    c.get(f"{API}/billing/status", timeout=30)
    _db().users.update_one({"user_id": uid}, {"$set": {"trial_started_at": (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()}})
    d = c.get(f"{API}/billing/status", timeout=30).json()
    assert d["reason"] == "expired" and d["access"] is False
    r = c.get(f"{API}/exercises", timeout=30)
    assert r.status_code == 402 and "trial has ended" in r.json()["detail"]
    assert c.post(f"{API}/exercises", json={"name": "TEST_x", "day": 0, "sets": 1, "reps": 1}, timeout=30).status_code == 402
    assert c.get(f"{API}/streak", timeout=30).status_code == 402
    # expired user can still check out
    r = c.post(f"{API}/billing/checkout", json={"lookup_key": "vpt_monthly", "origin_url": ORIGIN}, timeout=60)
    assert r.status_code == 200


def test_expired_with_active_subscription_regains_access(users):
    uid, tok = users["bb"]
    db = _db()
    db.subscriptions.insert_one({"subscription_id": "sub_TEST_fake", "user_id": uid, "status": "active", "lookup_key": "vpt_yearly",
                                 "current_period_end": (datetime.now(timezone.utc) + timedelta(days=365)).isoformat(),
                                 "cancel_at_period_end": False, "updated_at": datetime.now(timezone.utc).isoformat()})
    c = _c(tok)
    d = c.get(f"{API}/billing/status", timeout=30).json()
    assert d["reason"] == "subscribed" and d["plan"] == "Yearly" and d["access"] is True
    assert c.get(f"{API}/exercises", timeout=30).status_code == 200
    r = c.post(f"{API}/billing/checkout", json={"lookup_key": "vpt_monthly", "origin_url": ORIGIN}, timeout=30)
    assert r.status_code == 400 and "already" in r.text
    db.subscriptions.update_one({"subscription_id": "sub_TEST_fake"}, {"$set": {"status": "canceled"}})
    assert c.get(f"{API}/exercises", timeout=30).status_code == 402
    db.subscriptions.delete_many({"subscription_id": "sub_TEST_fake"})


# --- free access
def test_free_access_email(users):
    uid, tok = users["bf"]
    c = _c(tok)
    c.get(f"{API}/billing/status", timeout=30)
    _db().users.update_one({"user_id": uid}, {"$set": {"emails": ["phil.goodwin2@gmail.com"],
                                                        "trial_started_at": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()}})
    d = c.get(f"{API}/billing/status", timeout=30).json()
    assert d["reason"] == "free" and d["access"] is True
    assert c.get(f"{API}/exercises", timeout=30).status_code == 200
    r = c.post(f"{API}/billing/checkout", json={"lookup_key": "vpt_yearly", "origin_url": ORIGIN}, timeout=30)
    assert r.status_code == 400


# --- webhook
def test_webhook_bad_signature():
    r = requests.post(f"{API}/stripe/webhook", data=b'{"type":"checkout.session.completed"}',
                      headers={"stripe-signature": "t=1,v1=bad", "Content-Type": "application/json"}, timeout=20)
    assert r.status_code == 400
    r = requests.post(f"{API}/stripe/webhook", data=b'{}', timeout=20)
    assert r.status_code == 400
