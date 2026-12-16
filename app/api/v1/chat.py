from asyncio import to_thread
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from google.genai import errors
from sqlalchemy.orm import Session

from app import telemetry
from app.api.dependencies import (
    enforce_guardrails,
    get_current_user,
    get_genai_client,
)
from app.content_pii import apply_pii
from app.content_secrets import apply_secret_mode
from app.core.config import settings
from app.schemas.chat import ChatRequest
from app.services.circuit_breaker import circuit_breaker
from app.services.cost_engine import cost_engine
from app.services.database import get_db
from app.services.models import Tenant
from app.services.provider import GeminiProvider, gemini_provider
from app.services.redis_client import get_redis_client
from app.services.shared_breaker import LocalBreaker, RedisBreaker

local_breaker = LocalBreaker(circuit_breaker)
from app.services.usage import usage_service

router = APIRouter(prefix="/api/v1", tags=["Chat"])


@router.post("/chat")
async def chat(
    http_response: Response,
    http_request: Request,
    request: ChatRequest = Depends(enforce_guardrails),
    current_user: dict = Depends(get_current_user),
    client=Depends(get_genai_client),
    db: Session = Depends(get_db),
):
    tenant_id = int(current_user["tenant_id"])
    user_id = int(current_user["user_id"])

    # ─────────────────────────────────────
    # Find tenant
    # ─────────────────────────────────────

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()

    if tenant is None:
        raise HTTPException(
            status_code=404,
            detail=f"Tenant {tenant_id} not found",
        )

    # ─────────────────────────────────────
    # Generate request ID
    # ─────────────────────────────────────

    provider = gemini_provider(client)
    request_id = str(uuid4())
    http_request.state.request_id = request_id
    message = apply_secret_mode(
        request.message, settings.content_secret_mode, stage="prompt"
    )

    # ─────────────────────────────────────
    # Calculate reservation
    # ─────────────────────────────────────

    pii_mode = settings.pii_tenant_modes.get(tenant_id, settings.pii_mode)
    message, pii_flags = apply_pii(message, pii_mode, settings.pii_locale)

    try:
        token_count = await provider.count(
            model=request.model,
            contents=message,
        )
    except (errors.APIError, httpx.RequestError):
        raise HTTPException(
            status_code=503,
            detail="LLM provider token counting is currently unavailable",
        )

    input_tokens_estimate = token_count.total_tokens or 0

    reserved_cost = cost_engine.estimate_reservation(
        model=request.model,
        input_tokens=input_tokens_estimate,
        max_output_tokens=request.max_tokens,
    )

    # ─────────────────────────────────────
    # Reserve budget
    # ─────────────────────────────────────

    try:
        with telemetry.stage("reserve"):
            usage = usage_service.reserve_budget(
                db=db,
                tenant_id=tenant_id,
                request_id=request_id,
                model=request.model,
                user_id=user_id,
                reserved_cost=reserved_cost,
            )

        db.commit()

    except ValueError as e:
        db.rollback()

        raise HTTPException(
            status_code=400,
            detail=str(e),
        )

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to reserve request budget",
        )

    # ─────────────────────────────────────
    # Circuit breaker
    # ─────────────────────────────────────

    breaker = local_breaker
    if (
        isinstance(client, GeminiProvider)
        and settings.circuit_breaker_backend == "redis"
    ):
        breaker = RedisBreaker(
            get_redis_client(),
            "gateway:breaker:gemini",
            local_breaker,
            probe_seconds=settings.provider_timeout_seconds + 60,
        )
    admission = await to_thread(breaker.admit)
    if admission is None:
        usage_service.settle_failure(
            db=db,
            usage=usage,
        )

        db.commit()

        raise HTTPException(
            status_code=503,
            detail=(
                "LLM provider is currently unavailable "
                "(circuit open). Try again shortly."
            ),
        )

    # ─────────────────────────────────────
    # Call upstream LLM
    # ─────────────────────────────────────

    usage_service.mark_dispatched(db, usage)
    try:
        with telemetry.stage("generate", provider_call=True):
            response = await provider.generate(
                model=request.model,
                contents=message,
                config={
                    "max_output_tokens": request.max_tokens,
                },
            )

    except httpx.TimeoutException:
        await to_thread(breaker.finish, admission, False)

        try:
            usage_service.settle_failure(
                db=db,
                usage=usage,
            )
            db.commit()

        except Exception:
            db.rollback()

            raise HTTPException(
                status_code=500,
                detail="LLM failed and usage settlement also failed",
            )

        raise HTTPException(
            status_code=504,
            detail="LLM provider request timed out",
        )

    except Exception:
        await to_thread(breaker.finish, admission, False)

        try:
            usage_service.settle_failure(
                db=db,
                usage=usage,
            )
            db.commit()

        except Exception:
            db.rollback()

            raise HTTPException(
                status_code=500,
                detail="LLM failed and usage settlement also failed",
            )

        raise HTTPException(
            status_code=502,
            detail="Upstream provider error",
        )

    # Gemini successfully responded.
    await to_thread(breaker.finish, admission, True)

    # ─────────────────────────────────────
    # Extract actual usage
    # ─────────────────────────────────────

    usage_metadata = provider.usage(response)
    for field in ("prompt", "completion"):
        count = getattr(usage_metadata, field, None)
        if type(count) is not int or count < 0:
            with telemetry.stage("settle"):
                usage_service.settle_success(
                    db,
                    usage,
                    usage.reserved_cost,
                    0,
                    0,
                    0,
                    0,
                    reason="incomplete_provider_usage",
                )
            db.commit()
            raise HTTPException(502, "Provider returned incomplete usage metadata")

    input_tokens = usage_metadata.prompt or 0
    thinking_tokens = usage_metadata.thinking or 0
    output_tokens = usage_metadata.completion or 0
    total_tokens = usage_metadata.total or (
        input_tokens + thinking_tokens + output_tokens
    )

    actual_cost = cost_engine.calculate_actual_cost(
        model=request.model,
        input_tokens=input_tokens,
        thinking_tokens=thinking_tokens,
        output_tokens=output_tokens,
    )

    try:
        with telemetry.stage("settle"):
            usage_service.settle_success(
                db=db,
                usage=usage,
                actual_cost=actual_cost,
                input_tokens=input_tokens,
                thinking_tokens=thinking_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
            )

        db.commit()

        db.refresh(usage)
        db.refresh(tenant)

    except Exception:
        # The original reservation was committed before the LLM call,
        # so rolling back only this transaction does not release it.
        db.rollback()

        # Start a new transaction and release the committed reservation.
        try:
            usage_service.settle_failure(
                db=db,
                usage=usage,
            )

            db.commit()

        except Exception:
            # Recovery itself failed. Roll back this attempt so the
            # session is left usable. The original HTTP error is still
            # returned below.
            db.rollback()

        raise HTTPException(
            status_code=500,
            detail="LLM succeeded but usage settlement failed",
        )
    # ─────────────────────────────────────
    # Return response
    # ─────────────────────────────────────

    http_request.state.cost = str(usage.actual_cost)
    answer = response.text
    if answer is not None:
        answer = apply_secret_mode(
            answer, settings.content_secret_mode, stage="response"
        )
        answer, categories = apply_pii(
            answer, pii_mode, settings.pii_locale, response=True
        )
        pii_flags.update(categories)
    if pii_flags:
        http_response.headers["X-PII-Flags"] = ",".join(sorted(pii_flags))
    return {
        "request_id": request_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "received_message": message,
        "input_tokens": input_tokens,
        "thinking_tokens": thinking_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "reserved_cost": str(usage.reserved_cost),
        "actual_cost": str(usage.actual_cost),
        "status": usage.status,
        "ai_response": answer,
        "total_spend": round(tenant.current_spend, 6),
    }
