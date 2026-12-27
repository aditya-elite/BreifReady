"""Pure-ASGI middleware: request body size cap and metadata-only access logging."""
from __future__ import annotations

import logging
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import DEFAULT_MESSAGES
from app.schemas.common import ErrorCode

access_logger = logging.getLogger("briefready.access")


class BodySizeLimitMiddleware:
    """Reject bodies over `max_bytes` before they are parsed, including chunked uploads that
    send no Content-Length header."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                too_big = not declared.isdigit() or int(declared) > self.max_bytes
            except ValueError:
                too_big = True  # malformed Content-Length
            if too_big:
                await self._reject(scope, receive, send)
                return

        # Buffer the (small, capped) body BEFORE the app sees it. Raising mid-stream is not
        # reliable: FastAPI's body parser converts unexpected exceptions into a generic 400.
        chunks: list[bytes] = []
        received = 0
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            received += len(body)
            if received > self.max_bytes:
                await self._reject(scope, receive, send)
                return
            chunks.append(body)
            more = message.get("more_body", False)

        replayed = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()  # later calls surface disconnects

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": ErrorCode.INVALID_INPUT.value,
                    "message": f"Request is too large (maximum {self.max_bytes // 1024} KB).",
                }
            },
        )
        await response(scope, receive, send)


class AccessLogMiddleware:
    """Logs METADATA ONLY: timestamp (from the log record), method, path, status, input length,
    latency. It never reads, stores or logs the request body, query string or headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        scope.setdefault("state", {})
        start = time.perf_counter()
        status = 500

        async def capture_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_send)
        finally:
            input_length = scope["state"].get("input_length")
            latency_ms = (time.perf_counter() - start) * 1000
            access_logger.info(
                "method=%s path=%s status=%d input_length=%s latency_ms=%.1f",
                scope["method"],
                scope["path"] if scope["path"] in {"/health", "/analyze", "/analyze/local", "/language/interpret", "/changes/reconcile", "/tests/generate"} else "<unmatched>",
                status,
                "-" if input_length is None else input_length,
                latency_ms,
            )


def safe_error_message(code: ErrorCode) -> str:
    return DEFAULT_MESSAGES[code]

class SecurityHeadersMiddleware:
    """Protect private analysis responses against shared caches and MIME sniffing."""
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def secure(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() not in {
                    b"cache-control", b"x-content-type-options", b"referrer-policy"
                }]
                message = {**message, "headers": headers + [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ]}
            await send(message)
        await self.app(scope, receive, secure if scope["type"] == "http" else send)
