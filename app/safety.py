import json
import logging
import uuid

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.accounts import throttle


def install(app, config):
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
            if path.startswith("/api/auth/"):
                throttle(request.client.host if request.client else "unknown", 60)
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                body = bytearray()
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > 1048576:
                        raise HTTPException(413)
                request._body = bytes(body)
            response = await call_next(request)
        except HTTPException as exc:
            response = JSONResponse({"detail": exc.detail}, exc.status_code)
        except Exception:
            if config.sentry_dsn:
                import sentry_sdk

                sentry_sdk.capture_message("Gateway failure " + rid)
            response = JSONResponse({"detail": "Gateway unavailable"}, 500)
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
        print(
            json.dumps(
                {
                    "request_id": rid,
                    "method": request.method,
                    "route": getattr(route, "path", "unknown"),
                    "status": response.status_code,
                }
            ),
            flush=True,
        )
        return response

    @app.on_event("startup")
    def validate():
        config.check()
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
            )
