from __future__ import annotations

import json
import logging
import re
import uuid
from secrets import compare_digest
from time import perf_counter
from typing import TYPE_CHECKING, cast

from fastapi import Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app import telemetry
from app.accounts import throttle
from app.content_secrets import install_log_scrubber
from app.services.database import get_db

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sentry_sdk._types import Event, Hint


def safe_sentry_event(event: Event, hint: Hint) -> Event | None:
    message = event.get("message", "")
    if not isinstance(message, str) or not re.fullmatch(
        r"Gateway failure [0-9a-f-]{36}", message
    ):
        return None
    fields = cast("Mapping[str, object]", event)
    safe_fields = {
        key: fields[key]
        for key in ("message", "event_id", "timestamp", "level", "platform")
        if key in fields
    }
    return cast("Event", safe_fields)


def install(app, config):
    @app.get("/api/metrics", include_in_schema=False)
    def metrics(request: Request, db=Depends(get_db)):
        if not config.metrics_token:
            raise HTTPException(404)
        authorization = request.headers.get("authorization", "").encode()
        if not compare_digest(
            authorization, ("Bearer " + config.metrics_token).encode()
        ):
            raise HTTPException(401)
        statuses = db.execute(
            text(
                "SELECT status,count(*) FROM usage_records "
                "WHERE status IN ('reserved','failed','completed') GROUP BY status"
            )
        )
        outcomes = db.execute(
            text(
                "SELECT reconciliation_reason,count(*) FROM usage_records "
                "WHERE reconciliation_reason IN ('expired_undispatched','expired_uncertain',"
                "'incomplete_provider_usage') AND status <> 'reserved' GROUP BY reconciliation_reason"
            )
        )
        payload = generate_latest(telemetry.registry) + generate_latest(
            telemetry.reservation_snapshot(statuses, outcomes)
        )
        return Response(payload, media_type=CONTENT_TYPE_LATEST)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.origin],
        allow_credentials=True,
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-Guardrail",
            "X-Organisation",
        ],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Check request fields"}, 422)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        started = perf_counter()
        rid = str(uuid.uuid4())
        path = request.url.path
        request.state.request_id = rid
        try:
            if (
                request.method not in ("GET", "HEAD", "OPTIONS")
                and path.startswith("/api/")
                and path != "/api/webhook"
            ):
                bearer = path.startswith("/api/v1/") and request.headers.get(
                    "authorization"
                )
                if not bearer and (
                    request.headers.get("origin") != config.origin
                    or request.headers.get("x-guardrail") != "1"
                ):
                    if path.startswith("/api/v1/") and not request.cookies.get(
                        "access"
                    ):
                        raise HTTPException(401)
                    raise HTTPException(403, "Invalid request origin")
            if path.startswith("/api/auth/") and path != "/api/auth/config":
                throttle(request.client.host if request.client else "unknown", 60)
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                body = bytearray()
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > 1048576:
                        raise HTTPException(413)
                request._body = bytes(body)
            with telemetry.stage("request") as span:
                span.set_attribute("gateway.request_id", rid)
                response = await call_next(request)
                span.set_attribute("gateway.request_id", request.state.request_id)
        except HTTPException as exc:
            response = JSONResponse(
                {"detail": exc.detail}, exc.status_code, headers=exc.headers
            )
        except Exception:
            if config.sentry_dsn:
                import sentry_sdk

                sentry_sdk.capture_message("Gateway failure " + rid)
            response = JSONResponse({"detail": "Gateway unavailable"}, 500)
        rid = request.state.request_id
        response.headers.update(
            {
                "X-Request-ID": rid,
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
            }
        )
        route = request.scope.get("route")
        route_name = getattr(route, "path", "unknown")
        elapsed = perf_counter() - started
        telemetry.requests.labels(route_name, response.status_code).inc()
        telemetry.latency.labels(route_name, response.status_code).observe(elapsed)
        print(
            json.dumps(
                {
                    "request_id": rid,
                    "method": request.method,
                    "route": route_name,
                    "status": response.status_code,
                    "tenant_id": getattr(request.state, "tenant_id", None),
                    "duration_ms": int(elapsed * 1000),
                    "cost": getattr(request.state, "cost", None),
                }
            ),
            flush=True,
        )
        return response

    @app.on_event("startup")
    def validate():
        config.check()
        telemetry.configure(config.otlp_traces_endpoint)
        install_log_scrubber(
            (
                config.gemini_api_key,
                config.jwt_secret,
                config.stripe_secret,
                config.stripe_webhook,
                config.encryption_key,
                config.github_secret,
                config.google_secret,
                config.otp_secret,
                config.resend_api_key,
                config.turnstile_secret,
                config.smtp_password,
                config.database_url,
                config.redis_url,
                config.sentry_dsn,
            )
        )
        if config.environment == "production":
            from app.hosted import master

            master()
            logging.disable(logging.CRITICAL)
        if config.sentry_dsn:
            import sentry_sdk

            sentry_sdk.init(
                dsn=config.sentry_dsn,
                default_integrations=False,
                send_default_pii=False,
                before_send=safe_sentry_event,
                include_local_variables=False,
            )
