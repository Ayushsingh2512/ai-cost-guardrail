"""One-use, browser-bound OAuth code flow for the hosted console."""

import base64
import hashlib
import hmac
import json
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import EmailStr, TypeAdapter
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts import clear, revoke_all, session
from app.core.config import settings
from app.email_codes import check_address, event, pending
from app.hosted import actor, create_org, digest, one, query, secret
from app.services.database import get_db
from app.services.redis_client import get_redis_client

router = APIRouter(prefix="/api/auth", tags=["Identity"])
Provider = Literal["github", "google"]
PROVIDERS = {
    "google": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "openid email profile",
    ),
    "github": (
        "https://github.com/login/oauth/authorize",
        "https://github.com/login/oauth/access_token",
        "read:user user:email",
    ),
}
keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=6)
COOKIE = "__Host-oauth"


def enabled(provider):
    return bool(
        getattr(settings, provider + "_id") and getattr(settings, provider + "_secret")
    )


@router.get("/config")
def config(request: Request, db: Session = Depends(get_db)):
    row = pending(db, request)
    return {
        "providers": [p for p in PROVIDERS if enabled(p)],
        "signup": settings.signup_allowed,
        "captcha": settings.turnstile_site_key if settings.turnstile_enabled else "",
        "cooldown": settings.otp_cooldown,
        "pending": row.purpose if row else None,
    }


def begin(provider, response, user=None, request=None):
    if not enabled(provider):
        raise HTTPException(503, "Provider is not configured.")
    state, verifier, nonce, browser = secret(), secret(), secret(), secret()
    uri = settings.callback(provider)
    data = {
        "provider": provider,
        "verifier": verifier,
        "nonce": nonce,
        "redirect": uri,
        "account": user["account_id"] if user else None,
        "session": digest(request.cookies.get("refresh", "")) if request else None,
    }
    get_redis_client().setex(
        "oauth:" + digest(browser + ":" + state), 600, json.dumps(data)
    )
    response.set_cookie(
        COOKIE,
        browser,
        max_age=600,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    url, _, scope = PROVIDERS[provider]
    params = {
        "response_type": "code",
        "client_id": getattr(settings, provider + "_id"),
        "redirect_uri": uri,
        "state": state,
        "scope": scope,
        "code_challenge": base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        )
        .decode()
        .rstrip("="),
        "code_challenge_method": "S256",
    }
    if provider == "google":
        params["nonce"] = nonce
    return url + "?" + urlencode(params)


@router.get("/providers")
def linked(user=Depends(actor), db: Session = Depends(get_db)):
    ids = (
        query(
            db,
            "SELECT provider FROM provider_identities WHERE account_id=:a",
            a=user["account_id"],
        )
        .scalars()
        .all()
    )
    return {"linked": ids, "available": [p for p in PROVIDERS if enabled(p)]}


@router.post("/providers/{provider}")
def link(provider: Provider, request: Request, response: Response, user=Depends(actor)):
    return {"url": begin(provider, response, user, request)}


@router.delete("/providers/{provider}")
def unlink(
    provider: Provider,
    request: Request,
    response: Response,
    user=Depends(actor),
    db: Session = Depends(get_db),
):
    account = user["account_id"]
    password = query(
        db,
        "SELECT password_hash IS NOT NULL FROM accounts WHERE id=:a FOR UPDATE",
        a=account,
    ).scalar()
    if not password and not one(
        db,
        "SELECT 1 FROM provider_identities WHERE account_id=:a AND provider<>:p",
        a=account,
        p=provider,
    ):
        raise HTTPException(409, "Add a password or another provider first.")
    if not query(
        db,
        "DELETE FROM provider_identities WHERE account_id=:a AND provider=:p RETURNING account_id",
        a=account,
        p=provider,
    ).scalar():
        raise HTTPException(404)
    revoke_all(db, account)
    event(db, account, "unlink." + provider)
    return session(db, response, account, user["tenant_id"])


@router.get("/{provider}")
def authorize(provider: Provider):
    response = RedirectResponse("/app/login")
    if not enabled(provider):
        return RedirectResponse("/app/login?oauth=unavailable")
    response.headers["location"] = begin(provider, response)
    return response


class Unverified(Exception):
    pass


def google_identity(token, nonce):
    key = keys.get_signing_key_from_jwt(token).key
    claims = jwt.decode(
        token,
        key,
        algorithms=["RS256"],
        audience=settings.google_id,
        issuer=["https://accounts.google.com", "accounts.google.com"],
        options={
            "require": [
                "exp",
                "iat",
                "iss",
                "aud",
                "nonce",
                "sub",
                "email",
                "email_verified",
            ],
            "strict_aud": True,
        },
    )
    if (
        not hmac.compare_digest(claims["nonce"], nonce)
        or claims.get("azp", settings.google_id) != settings.google_id
    ):
        raise ValueError("Invalid identity")
    if claims["email_verified"] is not True:
        raise Unverified
    return claims["sub"], claims["email"]


def exchange(provider, code, data):
    with httpx.Client(timeout=8) as client:
        result = (
            client.post(
                PROVIDERS[provider][1],
                data={
                    "client_id": getattr(settings, provider + "_id"),
                    "client_secret": getattr(settings, provider + "_secret"),
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": data["redirect"],
                    "code_verifier": data["verifier"],
                },
                headers={"Accept": "application/json"},
            )
            .raise_for_status()
            .json()
        )
        if result.get("error"):
            raise ValueError("Code rejected")
        if provider == "google":
            return google_identity(result["id_token"], data["nonce"])
        client.headers["Authorization"] = "Bearer " + result["access_token"]
        profile = client.get("https://api.github.com/user").raise_for_status().json()
        emails = (
            client.get("https://api.github.com/user/emails", params={"per_page": 100})
            .raise_for_status()
            .json()
        )
    primary = next(
        (
            item["email"]
            for item in emails
            if item["verified"] is True and item["primary"] is True
        ),
        None,
    )
    if not primary:
        raise Unverified
    return str(int(profile["id"])), primary


def resolve(db, request, provider, subject, email, data):
    identity = one(
        db,
        "SELECT account_id FROM provider_identities WHERE provider=:p AND subject=:s",
        p=provider,
        s=subject,
    )
    target = data["account"]
    if target is not None:
        user = actor(request, db)
        if (
            user["account_id"] != target
            or data["session"] != digest(request.cookies.get("refresh", ""))
            or user["email"] != email
            or identity
        ):
            raise HTTPException(403, "Sign in with the same verified address.")
        query(
            db, "SELECT id FROM accounts WHERE id=:a AND verified FOR UPDATE", a=target
        ).scalar_one()
        event(db, target, "link." + provider)
        revoke_all(db, target)
        tenant = user["tenant_id"]
        destination = "settings"
    elif identity:
        target = identity.account_id
        if not one(db, "SELECT 1 FROM accounts WHERE id=:a AND verified", a=target):
            raise HTTPException(403)
        tenant = None
        destination = ""
    else:
        if not settings.signup_allowed:
            raise HTTPException(403)
        check_address(email)
        target = query(
            db,
            "INSERT INTO accounts(email,verified) VALUES(:e,true) ON CONFLICT DO NOTHING RETURNING id",
            e=email,
        ).scalar()
        if not target:
            raise HTTPException(409)
        tenant = create_org(db, target, email, "My organisation")
        event(db, target, "signup." + provider)
        destination = "onboarding"
    if not identity:
        query(
            db,
            "INSERT INTO provider_identities(provider,subject,account_id) VALUES(:p,:s,:a)",
            p=provider,
            s=subject,
            a=target,
        )
    clear(request, db)
    response = RedirectResponse(settings.origin + "/app/" + destination)
    response.delete_cookie(COOKIE, secure=True, httponly=True)
    event(db, target, "signin." + provider)
    session(db, response, target, tenant)
    return response


@router.get("/{provider}/callback")
def callback(
    provider: Provider,
    request: Request,
    state: str = "",
    code: str = "",
    error: str = "",
    db: Session = Depends(get_db),
):
    browser = request.cookies.get(COOKIE)
    if not browser or not state or len(state) > 128:
        raise HTTPException(403, "Invalid or expired sign-in. Start again.")
    raw = get_redis_client().getdel("oauth:" + digest(browser + ":" + state))
    if not raw:
        raise HTTPException(403, "Invalid or expired sign-in. Start again.")
    data = json.loads(raw)
    redirect = urlsplit(settings.callback(provider))
    if (
        provider != data["provider"]
        or data["redirect"] != redirect.geturl()
        or request.url.path != redirect.path
        or request.headers.get("host") != redirect.netloc
        or not enabled(provider)
    ):
        raise HTTPException(403, "Invalid callback.")

    def failed(reason):
        response = RedirectResponse(settings.origin + "/app/login?oauth=" + reason)
        response.delete_cookie(COOKIE, secure=True, httponly=True)
        return response

    if error or not code:
        return failed("denied")
    try:
        subject, address = exchange(provider, code, data)
        if not subject:
            raise ValueError("Invalid provider ID")
        email = TypeAdapter(EmailStr).validate_python(address).lower()
        return resolve(db, request, provider, subject, email, data)
    except Unverified:
        return failed("unverified")
    except (IntegrityError, HTTPException):
        db.rollback()
        return failed("link")
    except (
        httpx.HTTPError,
        jwt.PyJWTError,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
    ):
        return failed("unavailable")
