import base64
import hashlib
import html
import json
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.database import get_db

# TODO(pricing) Confirm all provisional limits and paid prices in plans.json.
plans = json.loads(Path(__file__).with_name("plans.json").read_text())
limits = {p["name"]: p["limit"] for p in plans}


def query(db, sql, **params):
    return db.execute(text(sql), params)


def one(db, sql, **params):
    return query(db, sql, **params).mappings().first()


def rows(db, sql, **params):
    return [dict(row) for row in query(db, sql, **params).mappings()]


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def secret():
    return secrets.token_urlsafe(32)


def audit(db, user, action):
    query(
        db,
        "INSERT INTO audit(tenant_id,actor,action) VALUES(:t,:a,:action)",
        t=user["tenant_id"],
        a=user["account_id"],
        action=action,
    )


def actor(request: Request, db: Session = Depends(get_db)):
    user = one(
        db,
        """SELECT m.*,a.email FROM sessions s JOIN memberships m USING(account_id,tenant_id)
    JOIN accounts a ON a.id=s.account_id WHERE s.access=:key AND s.expires>now() AND s.until_at>now() AND a.verified""",
        key=digest(request.cookies.get("access", "")),
    )
    if not user:
        raise HTTPException(401, "Sign in again")
    expected = request.headers.get("X-Organisation")
    if expected and expected != str(user.tenant_id):
        raise HTTPException(409, "Organisation changed. Reload this page.")
    return dict(user)


def admin(user=Depends(actor)):
    if user["role"] == "member":
        raise HTTPException(403, "Administrator required")
    return user


def owner(user=Depends(admin)):
    if user["role"] != "owner":
        raise HTTPException(403, "Owner required")
    return user


def master():
    key = base64.urlsafe_b64decode(settings.encryption_key)
    if len(key) != 32:
        raise RuntimeError("Expected 32-byte encryption key")
    return AESGCM(key)


def seal(tenant, value):
    aad = str(tenant).encode()
    data_key = AESGCM.generate_key(bit_length=256)
    nonce = secrets.token_bytes(12)
    return (
        nonce
        + master().encrypt(nonce, data_key, aad)
        + AESGCM(data_key).encrypt(nonce, value.encode(), aad)
    )


def unseal(tenant, blob):
    aad = str(tenant).encode()
    key = master().decrypt(blob[:12], blob[12:60], aad)
    return AESGCM(key).decrypt(blob[:12], blob[60:], aad).decode()


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class SMTP:
    def send(self, to, subject, body):
        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        message.add_alternative(html_body(body), subtype="html")
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=8) as client:
            client.starttls(context=ssl.create_default_context())
            client.login(settings.smtp_user, settings.smtp_password)
            client.send_message(message)


class DevelopmentMail:
    def send(self, to, subject, body):
        # Deliberate development-only mail sink. Never send this stream to production logs.
        if settings.environment == "development":
            print(json.dumps({"dev_mail": subject, "body": body}), flush=True)


def mailer() -> Mailer:
    if settings.mail_backend == "resend":
        return Resend()
    if settings.environment == "production" or settings.mail_backend == "smtp":
        return SMTP()
    return DevelopmentMail()


def html_body(body):
    return "<p>" + html.escape(body).replace("\n", "<br>") + "</p>"


class Resend:
    def send(self, to, subject, body):
        httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + settings.resend_api_key},
            json={
                "from": settings.mail_from,
                "to": [to],
                "subject": subject,
                "text": body,
                "html": html_body(body),
            },
            timeout=8,
        ).raise_for_status()


def create_org(db, account, email, name):
    tenant = query(
        db,
        "INSERT INTO tenants(name,monthly_budget,current_spend) VALUES(:name,100,0) RETURNING id",
        name=name,
    ).scalar_one()
    query(db, "INSERT INTO controls(tenant_id) VALUES(:t)", t=tenant)
    add_member(db, tenant, account, email, "owner")
    return tenant


def add_member(db, tenant, account, email, role):
    uid = query(
        db,
        "INSERT INTO users(tenant_id,email) VALUES(:t,:email) RETURNING id",
        t=tenant,
        email=email,
    ).scalar_one()
    query(
        db,
        "INSERT INTO memberships VALUES(:a,:t,:u,:r)",
        a=account,
        t=tenant,
        u=uid,
        r=role,
    )


def control(db, t):
    row = one(
        db,
        "SELECT *,date_trunc('month',now() at time zone 'UTC')::date AS current_period FROM controls WHERE tenant_id=:t FOR UPDATE",
        t=t,
    )
    if not row:
        raise HTTPException(403, "Organisation unavailable")
    if row["period"] != row["current_period"]:
        query(
            db,
            "UPDATE controls SET period=:p,requests=0 WHERE tenant_id=:t",
            p=row["current_period"],
            t=t,
        )
        query(
            db,
            "UPDATE tenants SET current_spend=coalesce((SELECT sum(reserved_cost) FROM usage_records WHERE tenant_id=:t AND status='reserved'),0) WHERE id=:t",
            t=t,
        )
        return control(db, t)
    return row
