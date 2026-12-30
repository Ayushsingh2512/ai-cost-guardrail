from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google import genai

from app import telemetry
from app.core.config import settings
from app.core.security import verify_access_token
from app.hosted import actor, control, digest, limits, one, query, unseal
from app.schemas.chat import ChatRequest
from app.schemas.rag import RAGRequest
from app.services.database import get_db
from app.services.guardrail import RateLimitExceeded, guardrail_service
from app.services.provider import GeminiProvider
from app.services.redis_client import get_redis_client

security = HTTPBearer(auto_error=False)

RAG_MODEL = "gemini-3-flash-preview"
RAG_MAX_OUTPUT_TOKENS = 2000


def get_current_user(
    request: Request,
    db=Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict:
    with telemetry.stage("auth"):
        user = authenticate(request, db, credentials)
    tenant_id = int(user["tenant_id"])
    request.state.tenant_id = tenant_id
    plan = query(
        db, "SELECT plan FROM controls WHERE tenant_id=:t", t=tenant_id
    ).scalar()
    user["plan"] = plan or "Free"
    return user


def authenticate(request, db, credentials) -> dict:
    """Extract and verify the JWT from the Authorization header."""

    if credentials is None:
        if request.headers.get("authorization"):
            raise HTTPException(401)
        return actor(request, db)
    if credentials.credentials.startswith("acg_"):
        key = one(
            db,
            "UPDATE gateway_keys SET last_used=now() WHERE digest=:d AND EXISTS (SELECT 1 FROM memberships m JOIN accounts a ON m.account_id=a.id WHERE m.tenant_id=gateway_keys.tenant_id AND m.user_id=gateway_keys.user_id AND a.verified) RETURNING tenant_id,user_id,id AS gateway_key_id",
            d=digest(credentials.credentials),
        )
        if not key:
            raise HTTPException(401)
        db.commit()
        return dict(key)
    try:
        payload = verify_access_token(credentials.credentials)

        tenant_id = payload.get("tenant_id")
        user_id = payload.get("user_id")

        if not tenant_id or not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid token payload",
            )

        return {
            "tenant_id": tenant_id,
            "user_id": user_id,
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        )


async def get_genai_client(
    request: Request, user=Depends(get_current_user), db=Depends(get_db)
):
    t = int(user["tenant_id"])
    # FastAPI resolves sibling dependencies even when body validation fails.
    from pydantic import ValidationError

    schema = RAGRequest if request.url.path.endswith("/rag/query") else ChatRequest
    try:
        schema.model_validate(await request.json())
    except (ValidationError, ValueError):
        raise HTTPException(422, "Invalid gateway request")
    if not one(db, "SELECT 1 FROM tenants WHERE id=:t", t=t):
        raise HTTPException(404, f"Tenant {t} not found")
    row = control(db, t)
    if not one(
        db,
        "SELECT 1 FROM users WHERE id=:u AND tenant_id=:t",
        u=int(user["user_id"]),
        t=t,
    ):
        raise HTTPException(403)
    plan = row.plan if settings.billing_enabled else "Free"
    if row.requests >= limits[plan]:
        raise HTTPException(402, "Monthly plan limit reached")
    if not row.provider:
        raise HTTPException(400, "Add a Gemini key first")
    query(db, "UPDATE controls SET requests=requests+1 WHERE tenant_id=:t", t=t)
    key = unseal(t, row.provider)
    db.commit()
    if settings.stub_provider and settings.environment != "production":
        from app.stub import Stub

        yield Stub()
        return
    client = genai.Client(
        api_key=key, http_options={"timeout": settings.provider_timeout_seconds * 1000}
    )
    try:
        yield GeminiProvider(client)
    finally:
        await client.aio.aclose()
        client.close()


def _check_guardrails(
    *,
    current_user,
    redis_client,
    model,
    max_tokens,
):
    try:
        guardrail_service.check_model_policy(model)
        guardrail_service.check_token_limit(
            max_tokens=max_tokens,
            model=model,
        )
        with telemetry.stage("rate_limit"):
            plan_name = (
                current_user.get("plan", "Free") if settings.billing_enabled else "Free"
            )
            plan = settings.plan_rate_limits[plan_name]
            key_id = current_user.get("gateway_key_id")
            key_params = (
                {"key_id": key_id, "key_limit": plan.key} if key_id is not None else {}
            )
            guardrail_service.check_rate_limit(
                redis_client,
                int(current_user["tenant_id"]),
                limit=plan.tenant,
                window_seconds=settings.rate_limit_window_seconds,
                **key_params,
            )

    except RateLimitExceeded as exc:
        telemetry.rate_rejections.inc()
        raise HTTPException(
            status_code=429,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


def enforce_guardrails(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user),
    redis_client=Depends(get_redis_client),
) -> ChatRequest:
    _check_guardrails(
        current_user=current_user,
        redis_client=redis_client,
        model=request.model,
        max_tokens=request.max_tokens,
    )

    return request


def enforce_rag_guardrails(
    request: RAGRequest,
    current_user: dict = Depends(get_current_user),
    redis_client=Depends(get_redis_client),
) -> RAGRequest:
    _check_guardrails(
        current_user=current_user,
        redis_client=redis_client,
        model=RAG_MODEL,
        max_tokens=RAG_MAX_OUTPUT_TOKENS,
    )

    return request
