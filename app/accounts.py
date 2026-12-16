import base64
import hashlib
from urllib.parse import urlencode

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.hosted import (
    actor,
    audit,
    create_org,
    digest,
    mailer,
    one,
    query,
    rows,
    secret,
)
from app.schemas import hosted as schema
from app.services.database import get_db
from app.services.redis_client import get_redis_client

router = APIRouter(prefix="/api", tags=["Accounts"])
hasher = PasswordHasher()
dummy = hasher.hash(secret())


class Email(BaseModel):
    email: EmailStr


class Credentials(Email):
    password: str = Field(min_length=12, max_length=256)


class Token(BaseModel):
    token: str = Field(min_length=30, max_length=128)


class Reset(Token):
    password: str = Field(min_length=12, max_length=256)


class Org(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Selection(BaseModel):
    tenant_id: int


class Message(BaseModel):
    message: str = "Check your email for the next step."


def throttle(key, limit):
    cache = get_redis_client()
    key = "auth:" + digest(key)
    with cache.pipeline() as pipe:
        pipe.incr(key)
        pipe.expire(key, 900, nx=True)
        count, _ = pipe.execute()
    if count > limit:
        raise HTTPException(429, "Try again in 15 minutes")


def challenge(db, account, purpose, background, binding=""):
    token = secret()
    query(
        db,
        "DELETE FROM challenges WHERE account_id=:a AND purpose=:p",
        a=account.id,
        p=purpose,
    )
    query(
        db,
        "INSERT INTO challenges VALUES(:token,:a,:p,now()+interval '30 minutes')",
        token=digest(binding + token),
        a=account.id,
        p=purpose,
    )
    db.commit()
    background.add_task(
        mailer().send,
        account.email,
        purpose,
        settings.origin + "/app/" + purpose + "#" + token,
    )


def consume(db, token, purpose):
    account = query(
        db,
        "DELETE FROM challenges WHERE token=:token AND purpose=:p AND expires>now() RETURNING account_id",
        token=digest(token),
        p=purpose,
    ).scalar()
    if not account:
        raise HTTPException(400, "Link expired or already used")
    return account


def session(db, response, a, t=None) -> Selection:
    if t is None:
        t = query(
            db,
            "SELECT tenant_id FROM memberships WHERE account_id=:a ORDER BY tenant_id LIMIT 1",
            a=a,
        ).scalar()
    if not t:
        raise HTTPException(403, "No organisation")
    access, refresh = secret(), secret()
    query(
        db,
        "INSERT INTO sessions VALUES(:access,:refresh,:a,:t,now()+interval '10 minutes',now()+interval '14 days')",
        access=digest(access),
        refresh=digest(refresh),
        a=a,
        t=t,
    )
    audit(db, {"account_id": a, "tenant_id": t}, "session.created")
    db.commit()
    for name, value, age in [("access", access, 600), ("refresh", refresh, 1209600)]:
        response.set_cookie(
            name,
            value,
            max_age=age,
            secure=True,
            httponly=True,
            samesite="lax",
            path="/api",
        )
    return Selection(tenant_id=t)


@router.post("/auth/signup")
def signup(
    body: Credentials,
    response: Response,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Message:
    email = body.email.lower()
    throttle(email + ":signup", 4)
    account = one(
        db,
        "INSERT INTO accounts(email,password_hash) VALUES(:email,:password) ON CONFLICT(email) DO UPDATE SET password_hash=excluded.password_hash WHERE NOT accounts.verified RETURNING *",
        email=email,
        password=hasher.hash(body.password),
    )
    # A link alone must never activate a password chosen in a different browser.
    nonce = secret()
    response.set_cookie(
        "__Host-signup",
        nonce,
        max_age=1800,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    if account:
        challenge(db, account, "verify", background, nonce + ".")
    return Message(message="Check your email and open the link in this browser.")


@router.post("/auth/verify")
def verify(
    body: Token, request: Request, response: Response, db: Session = Depends(get_db)
) -> Selection:
    nonce = request.cookies.get("__Host-signup")
    if not nonce:
        raise HTTPException(
            400, "Open the newest link in the browser you signed up with."
        )
    a = consume(db, nonce + "." + body.token, "verify")
    response.delete_cookie("__Host-signup", secure=True, httponly=True, path="/")
    email = query(
        db,
        "UPDATE accounts SET verified=true WHERE id=:a AND NOT verified RETURNING email",
        a=a,
    ).scalar()
    if not email:
        raise HTTPException(400, "Already verified")
    return session(db, response, a, create_org(db, a, email, "My organisation"))


@router.post("/auth/login")
def login(
    body: Credentials, response: Response, db: Session = Depends(get_db)
) -> Selection:
    email = body.email.lower()
    throttle(email + ":login", 8)
    account = one(
        db, "SELECT * FROM accounts WHERE email=:email AND verified", email=email
    )
    try:
        hasher.verify(
            account.password_hash if account and account.password_hash else dummy,
            body.password,
        )
    except VerificationError:
        raise HTTPException(401, "Invalid credentials")
    if not account or not account.password_hash:
        raise HTTPException(401, "Invalid credentials")
    return session(db, response, account.id)


@router.post("/auth/forgot")
def forgot(
    body: Email, background: BackgroundTasks, db: Session = Depends(get_db)
) -> Message:
    email = body.email.lower()
    throttle(email + ":forgot", 4)
    account = one(
        db,
        "SELECT * FROM accounts WHERE email=:email AND verified FOR UPDATE",
        email=email,
    )
    if account:
        challenge(db, account, "reset", background)
    return Message()


@router.post("/auth/reset")
def reset(body: Reset, db: Session = Depends(get_db)) -> Message:
    a = consume(db, body.token, "reset")
    query(
        db,
        "UPDATE accounts SET password_hash=:password WHERE id=:a",
        a=a,
        password=hasher.hash(body.password),
    )
    query(db, "DELETE FROM sessions WHERE account_id=:a", a=a)
    db.commit()
    return Message(message="Password updated. Sign in again.")


def clear(request, db):
    return one(
        db,
        "DELETE FROM sessions WHERE refresh=:refresh RETURNING *",
        refresh=digest(request.cookies.get("refresh", "")),
    )


@router.post("/auth/logout")
def logout(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> Message:
    clear(request, db)
    db.commit()
    for key in ("access", "refresh"):
        response.delete_cookie(key, path="/api", secure=True, httponly=True)
    return Message(message="Signed out")


@router.post("/auth/refresh")
def refresh(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> Selection:
    old = clear(request, db)
    if not old or not query(db, "SELECT now()<:expiry", expiry=old.until_at).scalar():
        raise HTTPException(401)
    return session(db, response, old.account_id, old.tenant_id)


@router.get("/me", response_model=schema.Identity)
def me(user=Depends(actor), db: Session = Depends(get_db)) -> dict:
    return {
        **user,
        "organisations": rows(
            db,
            "SELECT t.id,t.name,m.role FROM memberships m JOIN tenants t ON t.id=m.tenant_id WHERE account_id=:a",
            a=user["account_id"],
        ),
    }


@router.post("/orgs")
def organisation(
    body: Org, user=Depends(actor), db: Session = Depends(get_db)
) -> Selection:
    t = create_org(db, user["account_id"], user["email"], body.name)
    db.commit()
    return Selection(tenant_id=t)


@router.post("/active")
def switch(
    body: Selection,
    request: Request,
    response: Response,
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> Selection:
    a = user["account_id"]
    if not one(
        db,
        "SELECT 1 FROM memberships WHERE tenant_id=:t AND account_id=:a",
        a=a,
        t=body.tenant_id,
    ):
        raise HTTPException(403)
    clear(request, db)
    return session(db, response, a, body.tenant_id)


@router.get("/auth/github")
def github():
    if not settings.github_id:
        raise HTTPException(503, "GitHub not configured")
    state, verifier = secret(), secret()
    get_redis_client().setex("oauth:" + digest(state), 600, verifier)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    response = RedirectResponse(
        "https://github.com/login/oauth/authorize?"
        + urlencode(
            {
                "client_id": settings.github_id,
                "state": state,
                "scope": "user:email",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "redirect_uri": settings.origin + "/api/auth/github/callback",
            }
        )
    )
    response.set_cookie(
        "oauth", state, max_age=600, secure=True, httponly=True, samesite="lax"
    )
    return response


@router.get("/auth/github/callback")
def callback(code: str, state: str, request: Request, db: Session = Depends(get_db)):
    if not state or request.cookies.get("oauth") != state:
        raise HTTPException(403)
    verifier = get_redis_client().getdel("oauth:" + digest(state))
    if not verifier:
        raise HTTPException(403)
    with httpx.Client(timeout=10) as client:
        token = (
            client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": settings.github_id,
                    "client_secret": settings.github_secret,
                    "code": code,
                    "code_verifier": verifier,
                    "redirect_uri": settings.origin + "/api/auth/github/callback",
                },
                headers={"Accept": "application/json"},
            )
            .json()
            .get("access_token")
        )
        if not token:
            raise HTTPException(401)
        client.headers["Authorization"] = "Bearer " + token
        gid = client.get("https://api.github.com/user").raise_for_status().json()["id"]
        emails = (
            client.get("https://api.github.com/user/emails").raise_for_status().json()
        )
    email = next(
        (e["email"].lower() for e in emails if e["verified"] and e["primary"]), None
    )
    if not email:
        raise HTTPException(403, "Verified email required")
    a = query(db, "SELECT id FROM accounts WHERE github_id=:gid", gid=gid).scalar()
    if not a:
        a = query(
            db,
            "INSERT INTO accounts(email,github_id,verified) VALUES(:email,:gid,true) ON CONFLICT DO NOTHING RETURNING id",
            email=email,
            gid=gid,
        ).scalar()
        if not a:
            raise HTTPException(403, "Use your original sign-in method")
        create_org(db, a, email, "My organisation")
    response = RedirectResponse(settings.origin + "/app/onboarding")
    response.delete_cookie("oauth", secure=True, httponly=True)
    session(db, response, a)
    return response
