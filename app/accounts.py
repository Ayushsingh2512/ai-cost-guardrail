from typing import Literal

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
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app import email_codes as otp
from app.core.config import settings
from app.hosted import (
    actor,
    audit,
    create_org,
    digest,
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


class Email(otp.Proof):
    email: EmailStr


class Credentials(Email):
    password: str = Field(min_length=12, max_length=256, repr=False)


class Reset(otp.Code):
    password: str = Field(min_length=12, max_length=256, repr=False)


class Org(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Selection(BaseModel):
    tenant_id: int


class Message(BaseModel):
    message: str = otp.SENT


def throttle(key, limit):
    cache = get_redis_client()
    key = "auth:" + digest(key)
    with cache.pipeline() as pipe:
        pipe.incr(key)
        pipe.expire(key, 900, nx=True)
        count, _ = pipe.execute()
    if count > limit:
        raise HTTPException(
            429, "Try again in 15 minutes", headers={"Retry-After": "900"}
        )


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
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Message:
    if not settings.signup_allowed:
        raise HTTPException(403, "Registration is closed.")
    email = body.email.lower()
    otp.check_address(email)
    otp.check_captcha(request, body.captcha)
    throttle(email + ":signup", 4)
    otp.admission(request, email, "verify")
    account = query(
        db,
        """INSERT INTO accounts(email,password_hash) VALUES(:email,:password)
    ON CONFLICT(email) DO UPDATE SET password_hash=excluded.password_hash
    WHERE NOT accounts.verified RETURNING id""",
        email=email,
        password=hasher.hash(body.password),
    ).scalar()
    otp.event(db, account, "signup")
    otp.issue(db, response, background, email, "verify", account)
    return Message()


@router.post("/auth/verify")
def verify(
    body: otp.Code, request: Request, response: Response, db: Session = Depends(get_db)
) -> Selection:
    if not settings.signup_allowed:
        raise HTTPException(403, "Registration is closed.")
    row = otp.consume(db, request, response, body.token, "verify")
    a = row.account_id
    email = query(
        db,
        "UPDATE accounts SET verified=true WHERE id=:a AND NOT verified RETURNING email",
        a=a,
    ).scalar()
    if not email:
        raise HTTPException(400, "Code unavailable.")
    clear(request, db)
    otp.event(db, a, "signin.signup")
    return session(db, response, a, create_org(db, a, email, "My organisation"))


@router.post("/auth/login")
def login(
    body: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Selection:
    email = body.email.lower()
    otp.limit("login-source", email + ":" + otp.address_ip(request), 8, 900)
    otp.limit("login-global", "login", 10000, 900)
    account = one(
        db, "SELECT * FROM accounts WHERE email=:email AND verified", email=email
    )
    try:
        hasher.verify(
            account.password_hash if account and account.password_hash else dummy,
            body.password,
        )
    except VerificationError:
        otp.event(db, account.id if account else None, "signin.password.failed")
        db.commit()
        raise HTTPException(401, "Invalid credentials")
    if not account or not account.password_hash:
        raise HTTPException(401, "Invalid credentials")
    clear(request, db)
    otp.event(db, account.id, "signin.password")
    return session(db, response, account.id)


@router.post("/auth/forgot")
def forgot(
    body: Email,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Message:
    email = body.email.lower()
    otp.check_captcha(request, body.captcha)
    throttle(email + ":forgot", 4)
    otp.admission(request, email, "reset")
    account = query(
        db, "SELECT id FROM accounts WHERE email=:email AND verified", email=email
    ).scalar()
    otp.issue(db, response, background, email, "reset", account)
    return Message()


@router.post("/auth/resend")
def resend(
    body: otp.Proof,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Message:
    otp.check_captcha(request, body.captcha)
    row = otp.pending(db, request, True)
    if not row:
        raise HTTPException(400, "Code unavailable. Restart the request.")
    if (
        row.purpose not in ("verify", "reset")
        and actor(request, db)["account_id"] != row.account_id
    ):
        raise HTTPException(403)
    otp.admission(request, row.address, row.purpose)
    otp.issue(db, response, background, row.address, row.purpose, row.account_id)
    return Message()


@router.post("/auth/reset")
def reset(
    body: Reset, request: Request, response: Response, db: Session = Depends(get_db)
) -> Message:
    row = otp.consume(db, request, response, body.token, "reset")
    a = row.account_id
    if not query(
        db,
        "UPDATE accounts SET password_hash=:password WHERE id=:a AND email=:email AND verified RETURNING id",
        password=hasher.hash(body.password),
        a=a,
        email=row.address,
    ).scalar():
        raise HTTPException(400, "Code unavailable.")
    revoke_all(db, a)
    otp.event(db, a, "password.changed")
    db.commit()
    return Message(message="Password updated. Sign in again.")


def revoke_all(db, account):
    query(db, "DELETE FROM sessions WHERE account_id=:a", a=account)
    query(db, "DELETE FROM email_codes WHERE account_id=:a", a=account)


@router.post("/auth/logout-all")
def logout_all(
    response: Response, user=Depends(actor), db: Session = Depends(get_db)
) -> Message:
    revoke_all(db, user["account_id"])
    otp.event(db, user["account_id"], "session.logout_all")
    db.commit()
    for key in ("access", "refresh"):
        response.delete_cookie(key, path="/api", secure=True, httponly=True)
    return Message(message="Signed out on all devices.")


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


class Sensitive(otp.Proof):
    purpose: Literal["reauth", "delete"]


class NewAddress(Email, otp.Code):
    pass


@router.post("/auth/confirm")
def confirm(
    body: Sensitive,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> Message:
    otp.check_captcha(request, body.captcha)
    otp.admission(request, user["email"], body.purpose)
    otp.issue(db, response, background, user["email"], body.purpose, user["account_id"])
    return Message()


@router.post("/auth/email")
def new_address(
    body: NewAddress,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> Message:
    address = body.email.lower()
    otp.check_address(address)
    otp.check_captcha(request, body.captcha)
    otp.consume(db, request, response, body.token, "reauth", user["account_id"])
    otp.admission(request, address, "change")
    # Check uniqueness only after the recipient proves control of the address.
    otp.issue(db, response, background, address, "change", user["account_id"])
    return Message()


@router.post("/auth/email/verify")
def verify_address(
    body: otp.Code,
    request: Request,
    response: Response,
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> Selection:
    a = user["account_id"]
    row = otp.consume(db, request, response, body.token, "change", a)
    from sqlalchemy.exc import IntegrityError

    savepoint = db.begin_nested()
    try:
        query(db, "UPDATE accounts SET email=:e WHERE id=:a", e=row.address, a=a)
        query(
            db,
            "UPDATE users SET email=:e WHERE id IN (SELECT user_id FROM memberships WHERE account_id=:a)",
            e=row.address,
            a=a,
        )
    except IntegrityError:
        savepoint.rollback()
        db.commit()  # Consume the valid code even on address conflicts.
        raise HTTPException(400, "Unable to change address.")
    savepoint.commit()
    revoke_all(db, a)
    otp.event(db, a, "email.changed")
    return session(db, response, a, user["tenant_id"])


@router.delete("/auth/account")
def delete_account(
    body: otp.Code,
    request: Request,
    response: Response,
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> Message:
    a = user["account_id"]
    otp.consume(db, request, response, body.token, "delete", a)
    query(db, "SELECT id FROM accounts WHERE id=:a FOR UPDATE", a=a)
    if one(db, "SELECT 1 FROM memberships WHERE account_id=:a AND role='owner'", a=a):
        raise HTTPException(400, "Delete your owned organisations first.")
    query(
        db,
        "UPDATE users SET email='removed-'||id||'@invalid.invalid' WHERE id IN (SELECT user_id FROM memberships WHERE account_id=:a)",
        a=a,
    )
    query(db, "DELETE FROM accounts WHERE id=:a", a=a)
    otp.event(db, a, "account.deleted")
    db.commit()
    for key in ("access", "refresh"):
        response.delete_cookie(key, path="/api", secure=True, httponly=True)
    return Message(message="Account deleted.")
