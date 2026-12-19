"""VirtualPT subscription: 14-day trial, Stripe monthly/yearly plans, free-access emails."""

import os
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

try:
    from backend.clerk_auth import require_user, _http, CLERK_BACKEND_API, _secret_key
except ImportError:
    from clerk_auth import require_user, _http, CLERK_BACKEND_API, _secret_key

logger = logging.getLogger(__name__)
stripe_secret_key = os.environ.get("STRIPE_SECRET_KEY", "").strip()

if not stripe_secret_key:
    raise RuntimeError("STRIPE_SECRET_KEY is missing")

if not stripe_secret_key.startswith(("sk_test_", "sk_live_", "rk_test_", "rk_live_")):
    raise RuntimeError("STRIPE_SECRET_KEY has an invalid prefix")

stripe.api_key = stripe_secret_key
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", "14"))


def _norm_email(e: str) -> str:
    # Gmail ignores dots, so phil.goodwin2@ and philgoodwin2@ are the same inbox.
    e = e.strip().lower()
    local, _, domain = e.partition("@")
    if domain in ("gmail.com", "googlemail.com"):
        return local.split("+")[0].replace(".", "") + "@gmail.com"
    return e


FREE_EMAILS = {
    _norm_email(e)
    for e in os.environ.get("FREE_ACCESS_EMAILS", "").split(",")
    if e.strip()
}
PLANS = {"vpt_monthly": "Monthly", "vpt_yearly": "Yearly"}
ACTIVE = {"active", "trialing", "past_due"}
TAX_MODE = "full"  # digital app sold from a GB account: Stripe manages tax

db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
billing_router = APIRouter(prefix="/api")


def _now():
    return datetime.now(timezone.utc)


def _clerk_emails(user_id: str) -> list:
    r = _http.get(
        f"{CLERK_BACKEND_API}/users/{user_id}",
        timeout=10,
        headers={
            "Authorization": f"Bearer {_secret_key()}",
            "User-Agent": "emergent-clerk-auth",
        },
    )
    r.raise_for_status()
    return [
        e["email_address"].lower()
        for e in r.json().get("email_addresses", [])
        if (e.get("verification") or {}).get("status") == "verified"
    ]


async def get_account(user_id: str) -> dict:
    acc = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    stale = acc and (
        _now()
        - datetime.fromisoformat(acc.get("emails_checked_at") or acc["created_at"])
    ) > timedelta(minutes=10)
    if acc and not stale:
        return acc
    try:
        emails = await run_in_threadpool(_clerk_emails, user_id)
    except Exception as e:
        logger.error(f"Clerk user lookup failed: {e}")
        if acc:
            return acc
        raise HTTPException(
            status_code=503, detail="Couldn't check your account. Please try again."
        )
    if acc:
        # Re-read emails so a later-verified free-access address is picked up.
        await db.users.update_one(
            {"user_id": user_id},
            {"$set": {"emails": emails, "emails_checked_at": _now().isoformat()}},
        )
        return {**acc, "emails": emails}
    acc = {
        "user_id": user_id,
        "emails": emails,
        "trial_started_at": _now().isoformat(),
        "created_at": _now().isoformat(),
        "emails_checked_at": _now().isoformat(),
    }
    await db.users.update_one({"user_id": user_id}, {"$setOnInsert": acc}, upsert=True)
    return await db.users.find_one({"user_id": user_id}, {"_id": 0})


async def billing_state(user_id: str) -> dict:
    acc = await get_account(user_id)
    sub = await db.subscriptions.find_one(
        {"user_id": user_id}, {"_id": 0}, sort=[("updated_at", -1)]
    )
    trial_ends = datetime.fromisoformat(acc["trial_started_at"]) + timedelta(
        days=TRIAL_DAYS
    )
    state = {
        "trial_ends_at": trial_ends.isoformat(),
        "trial_days": TRIAL_DAYS,
        "plan": None,
        "renews_at": None,
        "cancel_at_period_end": False,
        "has_customer": bool(acc.get("stripe_customer_id")),
    }
    if FREE_EMAILS & {_norm_email(e) for e in acc.get("emails", [])}:
        return {**state, "access": True, "reason": "free"}
    if sub and sub.get("status") in ACTIVE:
        return {
            **state,
            "access": True,
            "reason": "subscribed",
            "plan": PLANS.get(sub.get("lookup_key")),
            "renews_at": sub.get("current_period_end"),
            "cancel_at_period_end": sub.get("cancel_at_period_end", False),
        }
    if _now() < trial_ends:
        return {**state, "access": True, "reason": "trial"}
    return {**state, "access": False, "reason": "expired"}


async def require_access(user: dict = Depends(require_user)) -> dict:
    if not (await billing_state(user["user_id"]))["access"]:
        raise HTTPException(
            status_code=402,
            detail="Your free trial has ended. Subscribe to keep using VirtualPT.",
        )
    return user


async def sync_subscription(sub_id: str, user_id: Optional[str] = None):
    sub = await run_in_threadpool(stripe.Subscription.retrieve, sub_id)
    item = sub["items"]["data"][0]
    uid = user_id or (sub.get("metadata") or {}).get("user_id")
    if not uid:
        acc = await db.users.find_one(
            {"stripe_customer_id": sub["customer"]}, {"user_id": 1}
        )
        uid = acc and acc["user_id"]
    if not uid:
        logger.warning(f"Subscription {sub_id} has no matching user")
        return
    period_end = item.get("current_period_end") or sub.get("current_period_end")
    await db.subscriptions.update_one(
        {"subscription_id": sub_id},
        {
            "$set": {
                "subscription_id": sub_id,
                "user_id": uid,
                "customer_id": sub["customer"],
                "status": sub["status"],
                "lookup_key": item["price"].get("lookup_key"),
                "current_period_end": (
                    datetime.fromtimestamp(period_end, timezone.utc).isoformat()
                    if period_end
                    else None
                ),
                "cancel_at_period_end": bool(
                    sub.get("cancel_at_period_end") or sub.get("cancel_at")
                ),
                "updated_at": _now().isoformat(),
            }
        },
        upsert=True,
    )


@billing_router.get("/billing/status")
async def get_billing_status(user: dict = Depends(require_user)):
    return await billing_state(user["user_id"])


class CheckoutBody(BaseModel):
    lookup_key: str
    origin_url: str


@billing_router.post("/billing/checkout")
async def create_checkout(body: CheckoutBody, user: dict = Depends(require_user)):
    if body.lookup_key not in PLANS:
        raise HTTPException(status_code=400, detail="Unknown plan")
    state = await billing_state(user["user_id"])
    if state["reason"] in ("subscribed", "free"):
        raise HTTPException(status_code=400, detail="You already have full access")
    prices = await run_in_threadpool(
        lambda: stripe.Price.list(
            lookup_keys=[body.lookup_key], active=True, limit=1
        ).data
    )
    logger.warning(
        "STRIPE PRICE CHECK: lookup_key=%s, prices_found=%d",
        body.lookup_key,
        len(prices),
    )
    if not prices:
        raise HTTPException(status_code=500, detail="Plan is not available right now")
    acc = await get_account(user["user_id"])
    customer = acc.get("stripe_customer_id")

    # Validate the existing Stripe customer
    if customer:
        try:
            existing = await run_in_threadpool(stripe.Customer.retrieve, customer)

            if existing.get("deleted"):
                logger.warning("Stored Stripe customer was deleted")
                customer = None

        except stripe.error.InvalidRequestError as e:
            if e.code != "resource_missing":
                raise

            logger.warning("Stored Stripe customer was not found")
            customer = None

    # Create a replacement only if necessary
    if not customer:
        emails = acc.get("emails") or []

        new_customer = await run_in_threadpool(
            stripe.Customer.create,
            email=emails[0] if emails else None,
            metadata={"user_id": user["user_id"]},
        )

        customer = new_customer.id

        await db.users.update_one(
            {"user_id": user["user_id"]}, {"$set": {"stripe_customer_id": customer}}
        )

    origin = body.origin_url.rstrip("/")
    sub_data = {"metadata": {"user_id": user["user_id"]}}
    trial_end = datetime.fromisoformat(state["trial_ends_at"])
    if trial_end - _now() > timedelta(hours=49):
        # Subscribing early keeps the rest of the free trial; first charge is when it ends.
        sub_data["trial_end"] = int(trial_end.timestamp())
    kwargs = dict(
        line_items=[{"price": prices[0].id, "quantity": 1}],
        mode="subscription",
        customer=customer,
        client_reference_id=user["user_id"],
        success_url=f"{origin}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/payment/cancel",
        metadata={"user_id": user["user_id"], "lookup_key": body.lookup_key},
        subscription_data=sub_data,
    )
    try:
        session = await run_in_threadpool(
            lambda: stripe.checkout.Session.create(
                **kwargs, managed_payments={"enabled": True}
            )
        )
    except stripe.error.InvalidRequestError as e:
        logger.warning(
            f"Managed payments unavailable, using Stripe Tax: {e.user_message}"
        )
        session = await run_in_threadpool(
            lambda: stripe.checkout.Session.create(
                **kwargs,
                automatic_tax={"enabled": True},
                billing_address_collection="required",
                customer_update={"address": "auto"},
            )
        )
    await db.payment_transactions.insert_one(
        {
            "session_id": session.id,
            "user_id": user["user_id"],
            "lookup_key": body.lookup_key,
            "amount": float(prices[0].unit_amount or 0) / 100,
            "currency": prices[0].currency,
            "status": "initiated",
            "payment_status": "pending",
            "created_at": _now().isoformat(),
            "updated_at": _now().isoformat(),
        }
    )
    return {"checkout_url": session.url, "session_id": session.id}


@billing_router.get("/payments/status/{session_id}")
async def get_payment_status(session_id: str, user: dict = Depends(require_user)):
    record = await db.payment_transactions.find_one(
        {"session_id": session_id, "user_id": user["user_id"]}, {"_id": 0}
    )
    if not record:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if record["payment_status"] != "paid":
        try:
            s = await run_in_threadpool(stripe.checkout.Session.retrieve, session_id)
            if s.payment_status == "paid" or s.status == "complete":
                await _mark_paid(session_id, s.subscription, user["user_id"])
                record = await db.payment_transactions.find_one(
                    {"session_id": session_id}, {"_id": 0}
                )
        except stripe.error.StripeError as e:
            logger.warning(f"Stripe status check failed: {e}")
    return {
        "session_id": session_id,
        "status": record["status"],
        "payment_status": record["payment_status"],
    }


async def _mark_paid(
    session_id: str, subscription_id: Optional[str], user_id: Optional[str]
):
    res = await db.payment_transactions.update_one(
        {"session_id": session_id, "payment_status": {"$ne": "paid"}},
        {
            "$set": {
                "status": "completed",
                "payment_status": "paid",
                "stripe_subscription_id": subscription_id,
                "updated_at": _now().isoformat(),
            }
        },
    )
    if subscription_id and (
        res.modified_count
        or not await db.subscriptions.find_one({"subscription_id": subscription_id})
    ):
        await sync_subscription(subscription_id, user_id)


class PortalBody(BaseModel):
    origin_url: str


@billing_router.post("/billing/portal")
async def billing_portal(body: PortalBody, user: dict = Depends(require_user)):
    acc = await get_account(user["user_id"])
    if not acc.get("stripe_customer_id"):
        raise HTTPException(status_code=400, detail="No subscription to manage")
    s = await run_in_threadpool(
        stripe.billing_portal.Session.create,
        customer=acc["stripe_customer_id"],
        return_url=body.origin_url.rstrip("/") + "/",
    )
    return {"url": s.url}


@billing_router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(
            payload, request.headers.get("stripe-signature", ""), STRIPE_WEBHOOK_SECRET
        )
    except (stripe.error.SignatureVerificationError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid signature")
    obj, t = event["data"]["object"], event["type"]
    if t == "checkout.session.completed":
        await _mark_paid(
            obj["id"],
            obj.get("subscription"),
            (obj.get("metadata") or {}).get("user_id"),
        )
    elif t in ("checkout.session.expired", "checkout.session.async_payment_failed"):
        await db.payment_transactions.update_one(
            {"session_id": obj["id"], "payment_status": {"$ne": "paid"}},
            {
                "$set": {
                    "status": "expired" if t.endswith("expired") else "failed",
                    "payment_status": "expired" if t.endswith("expired") else "failed",
                }
            },
        )
    elif t.startswith("customer.subscription."):
        await sync_subscription(obj["id"])
    return {"status": "ok"}
