"""Stable, safe API errors. Messages never contain client text or stack traces."""
from __future__ import annotations

from fastapi import HTTPException

from app.schemas.common import ErrorCode

STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.INVALID_INPUT: 422,
    ErrorCode.RATE_LIMIT_EXCEEDED: 429,
    ErrorCode.PROVIDER_TIMEOUT: 504,
    ErrorCode.PROVIDER_UNAVAILABLE: 503,
    ErrorCode.INVALID_MODEL_OUTPUT: 502,
    ErrorCode.INTERNAL_ERROR: 500,
}

DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_INPUT: "The request could not be accepted. Please check the text and try again.",
    ErrorCode.RATE_LIMIT_EXCEEDED: "Too many requests. Please wait a moment and try again.",
    ErrorCode.PROVIDER_TIMEOUT: "The analysis took too long. Please try again.",
    ErrorCode.PROVIDER_UNAVAILABLE: "The analysis service is temporarily unavailable. Please try again shortly.",
    ErrorCode.INVALID_MODEL_OUTPUT: "The analysis could not be validated, so no result is shown. Please try again.",
    ErrorCode.INTERNAL_ERROR: "Something went wrong on our side. Please try again.",
}


class ApiError(HTTPException):
    """An error with a stable machine-readable code.

    Subclasses FastAPI's HTTPException so it survives body-parsing code paths unchanged.
    """

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        message = message or DEFAULT_MESSAGES[code]
        super().__init__(
            status_code=status_code or STATUS_BY_CODE[code],
            detail=message,
            headers=headers,
        )
        self.code = code
        self.message = message
