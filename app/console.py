from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy.orm import Session

from app import email_codes as otp
from app.hosted import (
    actor,
    add_member,
    admin,
    audit,
    control,
    digest,
    one,
    owner,
    query,
    rows,
    seal,
    secret,
)
from app.schemas import hosted as schema
from app.services.database import get_db

router = APIRouter(prefix="/api", tags=["Organisation"])


class Budget(BaseModel):
    budget: Decimal = Field(gt=0, max_digits=12, decimal_places=6)
    thresholds: list[int] = Field(max_length=10)


class Provider(BaseModel):
    key: SecretStr = Field(min_length=12, max_length=512)


class Member(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"]


class Issued(BaseModel):
    key: str


class Confirm(otp.Code):
    confirm: Literal["DELETE"]


@router.get("/members")
def members(user=Depends(actor), db: Session = Depends(get_db)) -> list[dict]:
    return rows(
        db,
        "SELECT a.email,m.role,m.user_id FROM memberships m JOIN accounts a ON a.id=m.account_id WHERE tenant_id=:t ORDER BY m.user_id",
        t=user["tenant_id"],
    )


@router.post("/members")
def add(body: Member, user=Depends(owner), db: Session = Depends(get_db)) -> dict:
    account = one(
        db,
        "SELECT * FROM accounts WHERE email=:email AND verified",
        email=body.email.lower(),
    )
    t = user["tenant_id"]
    if not account or one(
        db,
        "SELECT 1 FROM memberships WHERE tenant_id=:t AND account_id=:a",
        t=t,
        a=account.id,
    ):
        raise HTTPException(400, "Unable to add member")
    add_member(db, t, account.id, account.email, body.role)
    audit(db, user, "member.add")
    db.commit()
    return {"ok": True}


@router.delete("/members/{uid}")
def remove(uid: int, user=Depends(owner), db: Session = Depends(get_db)) -> dict:
    if not query(
        db,
        "DELETE FROM memberships WHERE user_id=:u AND tenant_id=:t AND role!='owner' RETURNING user_id",
        u=uid,
        t=user["tenant_id"],
    ).scalar():
        raise HTTPException(404)
    audit(db, user, "member.remove")
    db.commit()
    return {"ok": True}


@router.get("/keys", response_model=list[schema.KeyInfo])
def keys(user=Depends(admin), db: Session = Depends(get_db)) -> list[dict]:
    return rows(
        db,
        "SELECT id,prefix,last_used FROM gateway_keys WHERE tenant_id=:t ORDER BY id",
        t=user["tenant_id"],
    )


def issue(db, user):
    key = "acg_" + secret()
    query(
        db,
        "INSERT INTO gateway_keys(tenant_id,user_id,prefix,digest) VALUES(:t,:u,:p,:d)",
        t=user["tenant_id"],
        u=user["user_id"],
        p=key[:12],
        d=digest(key),
    )
    audit(db, user, "key.create")
    db.commit()
    return Issued(key=key)


@router.post("/keys")
def create(user=Depends(admin), db: Session = Depends(get_db)) -> Issued:
    return issue(db, user)


def revoke(db, user, k):
    if not query(
        db,
        "DELETE FROM gateway_keys WHERE id=:k AND tenant_id=:t",
        k=k,
        t=user["tenant_id"],
    ).rowcount:
        raise HTTPException(404)
    audit(db, user, "key.revoke")


@router.delete("/keys/{k}")
def delete_key(k: int, user=Depends(admin), db: Session = Depends(get_db)) -> dict:
    revoke(db, user, k)
    db.commit()
    return {"ok": True}


@router.post("/keys/{k}/rotate")
def rotate(k: int, user=Depends(admin), db: Session = Depends(get_db)) -> Issued:
    revoke(db, user, k)
    return issue(db, user)


@router.get("/provider")
def provider(user=Depends(actor), db: Session = Depends(get_db)) -> dict:
    return {
        "configured": query(
            db,
            "SELECT provider IS NOT NULL FROM controls WHERE tenant_id=:t",
            t=user["tenant_id"],
        ).scalar()
    }


@router.put("/provider")
def save(body: Provider, user=Depends(admin), db: Session = Depends(get_db)) -> dict:
    t = user["tenant_id"]
    query(
        db,
        "UPDATE controls SET provider=:p WHERE tenant_id=:t",
        p=seal(t, body.key.get_secret_value()),
        t=t,
    )
    audit(db, user, "provider.replace")
    db.commit()
    return {"configured": True}


@router.delete("/provider")
def forget(user=Depends(admin), db: Session = Depends(get_db)) -> dict:
    query(
        db, "UPDATE controls SET provider=NULL WHERE tenant_id=:t", t=user["tenant_id"]
    )
    audit(db, user, "provider.delete")
    db.commit()
    return {"configured": False}


@router.get("/budget")
def budget(user=Depends(actor), db: Session = Depends(get_db)) -> Budget:
    return Budget(
        **one(
            db,
            "SELECT monthly_budget AS budget,thresholds FROM tenants JOIN controls ON id=tenant_id WHERE id=:t",
            t=user["tenant_id"],
        )
    )


@router.put("/budget")
def update(body: Budget, user=Depends(admin), db: Session = Depends(get_db)) -> Budget:
    if any(i < 1 or i > 100 for i in body.thresholds):
        raise HTTPException(422, "Thresholds must be percentages")
    t = user["tenant_id"]
    query(
        db,
        "UPDATE controls SET thresholds=:values WHERE tenant_id=:t",
        values=sorted(set(body.thresholds)),
        t=t,
    )
    query(db, "UPDATE tenants SET monthly_budget=:b WHERE id=:t", b=body.budget, t=t)
    audit(db, user, "budget.update")
    db.commit()
    return body


fields = """request_id,operation,model,input_tokens,output_tokens,thinking_tokens,total_tokens,
reserved_cost::text,actual_cost::text,status,created_at AT TIME ZONE 'UTC' AS created_at,finalized_at"""


@router.get("/usage", response_model=schema.UsagePage)
def usage(
    operation: Literal["embed", "generate"] | None = None,
    status: Literal["reserved", "completed", "failed"] | None = None,
    start: date | None = None,
    end: date | None = None,
    request_id: str | None = None,
    sort: Literal[
        "created_at",
        "actual_cost",
        "reserved_cost",
        "total_tokens",
        "operation",
        "status",
        "request_id",
    ] = "created_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=500),
    user=Depends(actor),
    db: Session = Depends(get_db),
) -> dict:
    params = {"t": user["tenant_id"]}
    where = " WHERE tenant_id=:t"
    for key, value, condition in [
        ("op", operation, "operation=:op"),
        ("s", status, "status=:s"),
        ("start", start, "created_at>=:start"),
        ("end", end, "created_at<:end + interval '1 day'"),
        ("rid", request_id, "request_id=:rid"),
    ]:
        if value is not None:
            where += " AND " + condition
            params[key] = value
    total = query(db, "SELECT count(*) FROM usage_records" + where, **params).scalar()
    items = rows(
        db,
        f"SELECT {fields} FROM usage_records"
        + where
        + f" ORDER BY usage_records.{sort} {direction},id DESC LIMIT :limit OFFSET :offset",
        **params,
        limit=size,
        offset=(page - 1) * size,
    )
    return {"total": total, "items": items}


@router.get("/summary", response_model=schema.Summary)
def summary(user=Depends(actor), db: Session = Depends(get_db)) -> dict:
    t = user["tenant_id"]
    result = one(
        db,
        """SELECT monthly_budget,coalesce(sum(actual_cost) FILTER(WHERE status='completed' AND u.created_at>=date_trunc('month',now() at time zone 'UTC')),0) spent,
    coalesce(sum(reserved_cost) FILTER(WHERE status='reserved'),0) reserved,
    count(distinct request_id) FILTER(WHERE status='reserved') active,
    count(distinct request_id) FILTER(WHERE operation='embed' AND u.created_at>=(now() at time zone 'UTC')::date) rag
    FROM tenants LEFT JOIN usage_records u ON u.tenant_id=tenants.id WHERE tenants.id=:t GROUP BY monthly_budget""",
        t=t,
    )
    series = rows(
        db,
        """SELECT created_at::date AS day,operation,sum(actual_cost)::text AS cost FROM usage_records WHERE tenant_id=:t AND status='completed' AND created_at>=(now() at time zone 'UTC')::date-30 GROUP BY 1,2 ORDER BY 1""",
        t=t,
    )
    return {
        "budget": str(result.monthly_budget),
        "spent": str(result.spent),
        "reserved": str(result.reserved),
        "available": str(result.monthly_budget - result.spent - result.reserved),
        "active": result.active,
        "rag": result.rag,
        "daily": series,
        "breakdown": rows(
            db,
            "SELECT operation,sum(actual_cost)::text cost FROM usage_records WHERE tenant_id=:t AND status='completed' AND created_at>=date_trunc('month',now() at time zone 'UTC') GROUP BY operation",
            t=t,
        ),
    }


@router.get("/export")
def export(user=Depends(owner), db: Session = Depends(get_db)) -> dict:
    t = user["tenant_id"]
    return {
        "budget": budget(user, db),
        "members": members(user, db),
        "usage": rows(
            db, f"SELECT {fields} FROM usage_records WHERE tenant_id=:t", t=t
        ),
        "audit": rows(db, "SELECT * FROM audit WHERE tenant_id=:t", t=t),
        "documents": rows(db, "SELECT * FROM documents WHERE tenant_id=:t", t=t),
        "chunks": rows(
            db,
            "SELECT id,document_id,chunk_index,page,text,metadata FROM document_chunks WHERE tenant_id=:t",
            t=t,
        ),
    }


@router.delete("/organisation")
def destroy(
    body: Confirm,
    request: Request,
    response: Response,
    user=Depends(owner),
    db: Session = Depends(get_db),
) -> dict:
    t = user["tenant_id"]
    otp.consume(db, request, response, body.token, "delete", user["account_id"])
    if control(db, t).subscription or one(
        db, "SELECT 1 FROM usage_records WHERE tenant_id=:t AND status='reserved'", t=t
    ):
        raise HTTPException(409, "Cancel billing and resolve pending requests first")
    query(db, "DELETE FROM usage_records WHERE tenant_id=:t", t=t)
    query(db, "DELETE FROM users WHERE tenant_id=:t", t=t)
    query(db, "DELETE FROM tenants WHERE id=:t", t=t)
    query(
        db,
        "DELETE FROM accounts WHERE id=:a AND NOT EXISTS(SELECT 1 FROM memberships WHERE account_id=:a)",
        a=user["account_id"],
    )
    db.commit()
    return {"deleted": True}
