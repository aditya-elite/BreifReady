"""Stateless endpoints for change reconciliation, language interpretation and test generation.

Nothing is stored or logged. Rule mode has its own generous limit; AI mode also counts against
the provider limit used by /analyze.
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, Request

from app.api.routes import client_ip, enforce_rate_limit
from app.config import Settings, get_settings
from app.errors import ApiError
from app.llm.base import LLMClient
from app.llm.factory import get_llm_provider
from app.schemas.common import ErrorCode
from app.schemas.workspace import GenerateTestsRequest, MessageRequest, ReconcileRequest
from app.services.language import detect_language, interpret
from app.services.reconcile import reconcile
from app.services.testgen import generate
from app.services.workspace_ai import ai_changes, ai_tests

router = APIRouter()


async def enforce_workspace_limit(request: Request) -> None:
    decision = request.app.state.workspace_limiter.check(client_ip(request))
    if not decision.allowed:
        raise ApiError(ErrorCode.RATE_LIMIT_EXCEEDED, headers={"Retry-After": str(decision.retry_after_s)})


@router.post("/language/interpret", dependencies=[Depends(enforce_workspace_limit)])
async def language_interpret(payload: MessageRequest, request: Request) -> dict:
    request.state.input_length = len(payload.text)
    return {"language": detect_language(payload.text), "statements": interpret(payload.text)}


@router.post("/changes/reconcile", dependencies=[Depends(enforce_workspace_limit)])
async def changes_reconcile(
    payload: ReconcileRequest,
    request: Request,
    make_llm: Callable[[], LLMClient] = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> dict:
    request.state.input_length = len(payload.text)
    proposals = reconcile(payload.requirements, payload.text)
    if payload.mode == "ai":
        await enforce_rate_limit(request)
        proposals = await ai_changes(make_llm(), payload.text, payload.requirements, proposals, settings)
    return {"mode": payload.mode, "language": detect_language(payload.text), "proposals": proposals}


@router.post("/tests/generate", dependencies=[Depends(enforce_workspace_limit)])
async def tests_generate(
    payload: GenerateTestsRequest,
    request: Request,
    make_llm: Callable[[], LLMClient] = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> dict:
    result = generate(payload.requirements)
    if payload.mode == "ai":
        await enforce_rate_limit(request)
        result = await ai_tests(make_llm(), payload.requirements, result, settings)
    return {"mode": payload.mode, **result}
