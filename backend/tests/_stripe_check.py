# helper: inspect Stripe checkout sessions/subscriptions for a test user (never prints secrets)
import sys, stripe
from dotenv import dotenv_values
from pymongo import MongoClient
E = dotenv_values("/app/backend/.env")
stripe.api_key = E.get("STRIPE_SECRET_KEY") or "sk_test_emergent"
db = MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
uid = sys.argv[1]
for tx in db.payment_transactions.find({"user_id": uid}, {"_id": 0}):
    s = stripe.checkout.Session.retrieve(tx["session_id"])
    print(tx["session_id"][:30], tx["lookup_key"], tx["payment_status"], "| stripe:", s.status, s.payment_status, s.subscription)
print("subs:", list(db.subscriptions.find({"user_id": uid}, {"_id": 0})))
print("user:", db.users.find_one({"user_id": uid}, {"_id": 0}))
