from typing import Literal

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.hosted import actor, audit, control, limits, one, owner, plans, query
from app.schemas import hosted as schema
from app.services.database import get_db

router = APIRouter(prefix="/api", tags=["Billing"])


class Upgrade(BaseModel):
    plan: Literal["Pro", "Team"]


class Link(BaseModel):
    url: str


def prices():
    return {"Pro": settings.stripe_pro, "Team": settings.stripe_team}


def require_billing():
    if not settings.billing_enabled:
        raise HTTPException(404, "Payments are disabled")


@router.get("/plans", response_model=list[schema.Plan])
def catalog() -> list[dict]:
    return (
        plans if settings.billing_enabled else [p for p in plans if p["name"] == "Free"]
    )


@router.get("/billing", response_model=schema.Billing)
def billing(user=Depends(actor), db: Session = Depends(get_db)) -> dict:
    row = control(db, user["tenant_id"])
    db.commit()
    plan = row.plan if settings.billing_enabled else "Free"
    return {
        "plan": plan,
        "limit": limits[plan],
        "used": row.requests,
        "status": row.status if settings.billing_enabled else "active",
        "portal": settings.billing_enabled and bool(row.customer),
        "billing_enabled": settings.billing_enabled,
    }


@router.post("/checkout", dependencies=[Depends(require_billing)])
def checkout(body: Upgrade, user=Depends(owner), db: Session = Depends(get_db)) -> Link:
    price = prices()[body.plan]
    if not price or not settings.stripe_secret:
        raise HTTPException(503, "Billing unavailable")
    t = user["tenant_id"]
    row = control(db, t)
    if row.subscription:
        raise HTTPException(409, "Use the customer portal")
    key = settings.stripe_secret
    customer = row.customer
    if not customer:
        customer = stripe.Customer.create(
            email=user["email"],
            api_key=key,
            idempotency_key=f"tenant-{t}",
        ).id
        query(
            db,
            "UPDATE controls SET customer=:customer WHERE tenant_id=:t",
            customer=customer,
            t=t,
        )
    url = settings.origin + "/app/billing"
    session = stripe.checkout.Session.create(
        mode="subscription",
        customer=customer,
        line_items=[{"price": price, "quantity": 1}],
        success_url=url,
        cancel_url=url,
        idempotency_key=f"checkout-{customer}-{body.plan}-{row.event_time}",
        api_key=key,
    )
    db.commit()
    return Link.model_validate({"url": session.url})


@router.post("/portal", dependencies=[Depends(require_billing)])
def portal(user=Depends(owner), db: Session = Depends(get_db)) -> Link:
    row = control(db, user["tenant_id"])
    if not row.customer or not settings.stripe_secret:
        raise HTTPException(409, "No billing profile")
    return Link(
        url=stripe.billing_portal.Session.create(
            customer=row.customer,
            return_url=settings.origin + "/app/billing",
            api_key=settings.stripe_secret,
        ).url
    )


@router.post("/webhook", dependencies=[Depends(require_billing)])
async def webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    if not settings.stripe_webhook:
        raise HTTPException(503)
    try:
        event = stripe.Webhook.construct_event(
            await request.body(),
            request.headers.get("stripe-signature", ""),
            settings.stripe_webhook,
        ).to_dict()
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid signature")
    if event.get("livemode", False) != settings.stripe_secret.startswith("sk_live_"):
        raise HTTPException(400)
    if not query(
        db,
        "INSERT INTO stripe_events(id) VALUES(:id) ON CONFLICT DO NOTHING RETURNING id",
        id=event["id"],
    ).scalar():
        return {"duplicate": True}
    obj = event["data"]["object"]
    kind = event["type"]
    row = one(
        db,
        "SELECT * FROM controls WHERE customer=:customer FOR UPDATE",
        customer=obj.get("customer"),
    )
    if row and kind in (
        "checkout.session.completed",
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "invoice.payment_failed",
        "invoice.paid",
    ):
        sub = (
            obj.get("id")
            if kind.startswith("customer.")
            else obj.get("subscription")
            or ((obj.get("parent") or {}).get("subscription_details") or {}).get(
                "subscription"
            )
        )
        if (
            sub
            and (not row.subscription or row.subscription == sub)
            and event["created"] >= row.event_time
        ):
            if kind == "customer.subscription.deleted":
                status, plan, sub = "canceled", "Free", None
            elif kind == "invoice.payment_failed":
                status, plan = "past_due", "Free"
            else:
                snapshot = (
                    stripe.Subscription.retrieve(
                        sub, api_key=settings.stripe_secret
                    ).to_dict()
                    if settings.stripe_secret
                    else obj
                )
                if snapshot.get("customer") != row.customer:
                    raise HTTPException(400)
                status = snapshot["status"]
                price = snapshot["items"]["data"][0]["price"]["id"]
                plan = next(
                    (
                        name
                        for name, p in prices().items()
                        if p and p == price and status in ("active", "trialing")
                    ),
                    "Free",
                )
            query(
                db,
                "UPDATE controls SET plan=:p,status=:s,subscription=:sub,event_time=:ts WHERE tenant_id=:t",
                p=plan,
                s=status,
                sub=sub,
                ts=event["created"],
                t=row.tenant_id,
            )
            audit(
                db,
                {"tenant_id": row.tenant_id, "account_id": None},
                "billing." + plan + "." + status,
            )
    db.commit()
    return {"received": True}
