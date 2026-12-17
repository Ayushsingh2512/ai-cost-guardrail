"""Browser-bound OTPs. Callers commit successful consumption with the protected action."""

import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings
from app.hosted import audit, digest, mailer, one, query, secret
from app.services.redis_client import get_redis_client

COOKIE = "__Host-signup"
SENT = "Check your email. If the address is eligible, a code was sent."
_LIMIT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 or redis.call('TTL',KEYS[1]) < 0 then
 redis.call('EXPIRE',KEYS[1],ARGV[1])
end
if count > tonumber(ARGV[2]) then return math.max(1,redis.call('TTL', KEYS[1])) end
return 0
"""


class Proof(BaseModel):
    captcha: str = Field(default="", max_length=2048, repr=False)


class Code(BaseModel):
    token: str = Field(pattern=r"^[0-9]{6}$", repr=False)


def address_ip(request):
    return request.client.host if request.client else "unknown"


def limit(scope, value, count, seconds):
    remaining = get_redis_client().eval(
        _LIMIT, 1, "otp:" + scope + ":" + digest(value), seconds, count
    )
    if remaining:
        raise HTTPException(
            429,
            "Please wait before trying again.",
            headers={"Retry-After": str(remaining)},
        )


def check_captcha(request, token):
    if not settings.turnstile_enabled:
        return
    try:
        result = (
            httpx.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={
                    "secret": settings.turnstile_secret,
                    "response": token,
                    "remoteip": address_ip(request),
                },
                timeout=5,
            )
            .raise_for_status()
            .json()
        )
        if (
            result.get("success") is True
            and result.get("hostname") == urlsplit(settings.origin).hostname
        ):
            return
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    raise HTTPException(400, "Complete the security check and try again.")


def check_address(email):
    domain = email.rsplit("@", 1)[-1].lower()
    if any(
        domain == suffix or domain.endswith("." + suffix)
        for item in settings.blocked_email_domains.split(",")
        if (suffix := item.strip().lower())
    ):
        raise HTTPException(400, "Choose an email address from another domain.")


def admission(request, email, purpose):
    limit("cooldown:" + purpose, email, 1, settings.otp_cooldown)
    limit("address", email, settings.otp_daily_email, 86400)
    limit("source", address_ip(request), settings.otp_daily_ip, 86400)
    limit("global", "send", settings.otp_daily_global, 86400)


def generate():
    return f"{secrets.randbelow(1000000):06d}"


def signature(binding, code):
    key = (settings.otp_secret or settings.jwt_secret).encode()
    return hmac.digest(
        key, ("email-otp:" + binding + ":" + code).encode(), "sha256"
    ).hex()


def deliver(address, code, purpose):
    action = {
        "verify": "verify your account",
        "reset": "reset your password",
        "change": "confirm your new email address",
        "reauth": "confirm a sensitive account change",
        "delete": "delete your account",
    }[purpose]
    body = f"Use this code to {action}: {code}\nIt expires in {settings.otp_minutes} minutes.\nIf you didn't request this, ignore this email."
    try:
        mailer().send(address, "Your Guardrail verification code", body)
    except Exception:
        # Transport exceptions can contain credentials or the full MIME body.
        return


def issue(db, response, background, address, purpose, account_id):
    nonce = secret()
    binding = digest(nonce)
    code = generate()
    query(
        db,
        """INSERT INTO email_codes(binding,purpose,address,account_id,digest,expires)
      VALUES(:b,:p,:address,:a,:d,clock_timestamp()+:ttl)
      ON CONFLICT(address,purpose) DO UPDATE SET binding=excluded.binding,account_id=excluded.account_id,
      digest=excluded.digest,expires=excluded.expires,remaining=5""",
        b=binding,
        p=purpose,
        address=address,
        a=account_id,
        d=signature(binding, code),
        ttl=timedelta(minutes=settings.otp_minutes),
    )
    response.set_cookie(
        COOKIE,
        nonce,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=3600,
    )
    db.commit()
    if account_id is not None:
        background.add_task(deliver, address, code, purpose)


def event(db, account_id, action):
    audit(db, {"account_id": account_id, "tenant_id": None}, action)


def pending(db, request, lock=False):
    binding = digest(request.cookies.get(COOKIE, ""))
    return one(
        db,
        "SELECT *,expires<=clock_timestamp() AS expired FROM email_codes WHERE binding=:b"
        + (" FOR UPDATE" if lock else ""),
        b=binding,
    )


def consume(db, request, response, code, purpose, account_id=None):
    limit("attempts", address_ip(request), 50, 900)
    row = pending(db, request, True)
    if (
        not row
        or row.purpose != purpose
        or (account_id is not None and row.account_id != account_id)
    ):
        raise HTTPException(
            400, "Code unavailable. Start again in the original browser."
        )
    valid = hmac.compare_digest(signature(row.binding, code), row.digest)
    if row.expired or row.remaining == 0 or not valid or row.account_id is None:
        if row.expired:
            message = "Code expired. Request a new code."
        elif row.remaining <= 1:
            message = "Too many attempts. Request a new code."
        else:
            message = "Incorrect code. Try again."
        query(
            db,
            "UPDATE email_codes SET remaining=greatest(0,remaining-1) WHERE binding=:b",
            b=row.binding,
        )
        event(db, row.account_id, "verification.failed." + purpose)
        db.commit()
        raise HTTPException(400, message)
    query(db, "DELETE FROM email_codes WHERE binding=:b", b=row.binding)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True)
    event(db, row.account_id, "verification.success." + purpose)
    return row


def cleanup(db):
    query(db, "DELETE FROM email_codes WHERE expires < now()-interval '1 hour'")
    query(
        db,
        "DELETE FROM accounts WHERE NOT verified AND created_at < now()-:age",
        age=timedelta(days=settings.unverified_days),
    )
    db.commit()
