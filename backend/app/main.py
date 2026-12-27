"""FastAPI application: CORS, middleware, exception handlers.

Run behind a proxy with:
    uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="<proxy ips>"
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from app.api.routes import router
from app.api.workspace_routes import router as workspace_router
from app.config import Settings, get_settings
from app.errors import DEFAULT_MESSAGES, ApiError
from app.middleware import AccessLogMiddleware, BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.schemas.common import ErrorCode
from app.services.rate_limiter import SlidingWindowRateLimiter

logger = logging.getLogger("briefready.main")


def _error_response(
    code: ErrorCode, message: str, status_code: int, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code.value, "message": message}},
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", **(headers or {})},
    )


def _validation_messages(exc: RequestValidationError) -> str:
    """Human-readable validation summary built ONLY from our own messages and field names.

    Pydantic's raw errors include the offending input (the client's text); it is deliberately
    never copied into the response or the logs.
    """
    messages: list[str] = []
    for err in exc.errors():
        msg = str(err.get("msg", "invalid"))
        msg = msg.removeprefix("Value error, ")
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query")]
        err_type = err.get("type", "")
        if err_type in ("json_invalid", "model_attributes_type"):
            msg = "Request body must be valid JSON"
        elif err_type == "missing":
            msg = f"Field '{loc[-1] if loc else 'text'}' is required"
        elif err_type == "extra_forbidden":
            msg = "Unexpected field in request"
        elif err_type != "value_error":
            msg = "Field is invalid" if not loc or loc[-1] not in {"text", "project_type_override"} else f"Field '{loc[-1]}' is invalid"
        if msg not in messages:
            messages.append(msg)
    return "; ".join(messages[:3]) or DEFAULT_MESSAGES[ErrorCode.INVALID_INPUT]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="BriefReady API",
        version="1.0.0",
        docs_url=None,  # no public interactive docs for a stateless private-input service
        redoc_url=None,
        openapi_url=None,
    )
    app.state.rate_limiter = SlidingWindowRateLimiter(
        settings.rate_limit_per_minute, settings.rate_limit_per_day
    )

    app.state.workspace_limiter = SlidingWindowRateLimiter(60, 1000)

    # Order matters: the LAST added middleware is the OUTERMOST. CORS must wrap everything so
    # that 413/422/429/5xx responses also carry CORS headers the browser can read.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
        allow_credentials=False,
        max_age=600,
    )

    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _error_response(exc.code, exc.message, exc.status_code, dict(exc.headers or {}) or None)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            ErrorCode.INVALID_INPUT, _validation_messages(exc), 422
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code >= 500:
            return _error_response(ErrorCode.INTERNAL_ERROR, DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR], exc.status_code)
        message = "Not found" if exc.status_code == 404 else "Method not allowed" if exc.status_code == 405 else "Bad request"
        return _error_response(ErrorCode.INVALID_INPUT, message, exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_error type=%s", type(exc).__name__)  # type only: no message, no trace
        return _error_response(ErrorCode.INTERNAL_ERROR, DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR], 500)

    app.include_router(router)
    app.include_router(workspace_router)
    return app


app = create_app()
