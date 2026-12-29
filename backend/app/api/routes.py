"""POST /analyze and GET /health."""
from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import APIRouter, Depends, Request

from app.config import Settings, get_settings
from app.errors import ApiError
from app.llm.base import LLMClient
from app.llm.factory import get_llm_provider
from app.schemas.common import ErrorCode
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalyzeResponse
from app.services.pipeline import run_pipeline
from app.services.rate_limiter import SlidingWindowRateLimiter

logger = logging.getLogger("briefready.api")
router = APIRouter()


def client_ip(request: Request) -> str:
    """The peer address as resolved by Uvicorn.

    With `--proxy-headers --forwarded-allow-ips=<proxy ips>` Uvicorn rewrites `client` from
    X-Forwarded-For ONLY when the direct peer is a trusted proxy. We read request.client.host
    and never parse X-Forwarded-For ourselves, so a client cannot spoof its own address.
    """
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(request: Request) -> None:
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    decision = limiter.check(client_ip(request))
    if not decision.allowed:
        raise ApiError(
            ErrorCode.RATE_LIMIT_EXCEEDED,
            headers={"Retry-After": str(decision.retry_after_s)},
        )


async def enforce_workspace_limit(request: Request) -> None:
    """Work done by built-in rules calls no provider, so it has its own, larger allowance."""
    decision = request.app.state.workspace_limiter.check(client_ip(request))
    if not decision.allowed:
        raise ApiError(ErrorCode.RATE_LIMIT_EXCEEDED, headers={"Retry-After": str(decision.retry_after_s)})


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    dependencies=[Depends(enforce_rate_limit)],  # runs before the body is validated or the LLM is called
)
async def analyze(
    payload: AnalyzeRequest,
    request: Request,
    make_llm: Callable[[], LLMClient] = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> AnalyzeResponse:
    request.state.input_length = len(payload.text)  # metadata for the access log; never the text
    llm = make_llm()  # after validation: misconfiguration is reported only for valid requests
    try:
        return await run_pipeline(payload, llm, settings)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail closed with a safe error, never a traceback
        logger.error("pipeline_unexpected_error type=%s", type(exc).__name__)
        raise ApiError(ErrorCode.INTERNAL_ERROR) from exc


@router.post("/analyze/local", response_model=AnalyzeResponse, dependencies=[Depends(enforce_workspace_limit)])
async def analyze_local(payload: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    """Explicit no-provider analysis; never falls back silently from /analyze."""
    from app.services.local_analysis import run_local_analysis
    request.state.input_length=len(payload.text)
    try:
        return await run_local_analysis(payload)
    except ApiError:
        raise
    except Exception as exc:
        logger.error("local_analysis_unexpected_error type=%s",type(exc).__name__)
        raise ApiError(ErrorCode.INTERNAL_ERROR) from exc
