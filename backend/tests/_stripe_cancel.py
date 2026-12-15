# helper: cancel a Stripe test subscription, deliver signed customer.subscription.deleted webhook, optionally expire trial
import sys, json, time, hmac, hashlib, requests, stripe
from datetime import datetime, timezone, timedelta
from dotenv import dotenv_values
from pymongo import MongoClient
E = dotenv_values("/app/backend/.env")
stripe.api_key = E.get("STRIPE_SECRET_KEY") or "sk_test_emergent"
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
uid, sub_id, expire = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
stripe.Subscription.cancel(sub_id)
payload = json.dumps({"id": "evt_TEST2", "object": "event", "type": "customer.subscription.deleted",
                      "data": {"object": {"id": sub_id, "object": "subscription"}}})
ts = str(int(time.time()))
sig = hmac.new(E["STRIPE_WEBHOOK_SECRET"].encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
r = requests.post(f"{BASE}/api/stripe/webhook", data=payload, headers={"stripe-signature": f"t={ts},v1={sig}", "Content-Type": "application/json"})
print("webhook:", r.status_code, r.text)
db = MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
print("sub row:", db.subscriptions.find_one({"subscription_id": sub_id}, {"_id": 0, "status": 1}))
if expire:
    db.users.update_one({"user_id": uid}, {"$set": {"trial_started_at": (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()}})
    print("trial expired")
