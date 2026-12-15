# helper: create a real Stripe test subscription for a test user and deliver a signed webhook (fallback: call sync_subscription)
import sys, json, time, hmac, hashlib, asyncio, requests, stripe
from dotenv import dotenv_values
E = dotenv_values("/app/backend/.env")
stripe.api_key = E.get("STRIPE_SECRET_KEY") or "sk_test_emergent"
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
uid, cus, key = sys.argv[1], sys.argv[2], sys.argv[3]
print("webhook secret set:", bool(E.get("STRIPE_WEBHOOK_SECRET")))
pm = stripe.PaymentMethod.attach("pm_card_visa", customer=cus)
stripe.Customer.modify(cus, invoice_settings={"default_payment_method": pm.id})
price = stripe.Price.list(lookup_keys=[key], active=True, limit=1).data[0]
sub = stripe.Subscription.create(customer=cus, items=[{"price": price.id}], metadata={"user_id": uid})
print("sub", sub.id, sub.status)
secret = E.get("STRIPE_WEBHOOK_SECRET")
if secret:
    payload = json.dumps({"id": "evt_TEST", "object": "event", "type": "customer.subscription.created",
                          "data": {"object": {"id": sub.id, "object": "subscription"}}})
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    r = requests.post(f"{BASE}/api/stripe/webhook", data=payload, headers={"stripe-signature": f"t={ts},v1={sig}", "Content-Type": "application/json"})
    print("webhook:", r.status_code, r.text)
else:
    sys.path.insert(0, "/app/backend")
    import os
    os.environ.update({k: v for k, v in E.items() if v})
    import billing
    asyncio.run(billing.sync_subscription(sub.id, uid))
    print("synced directly")
