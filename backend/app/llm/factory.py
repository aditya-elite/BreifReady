"""Select and construct the LLM adapter from environment configuration."""
from __future__ import annotations

import re
from collections.abc import Callable

from app.config import Settings, get_settings
from app.errors import ApiError
from app.llm.anthropic_client import AnthropicClient
from app.llm.base import LLMClient
from app.llm.gemini_client import GeminiClient
from app.llm.openai_client import OpenAIClient
from app.schemas.common import ErrorCode

SUPPORTED_PROVIDERS = ("openai", "anthropic", "gemini")


class LLMConfigError(Exception):
    """LLM_* environment variables are missing or invalid."""


def create_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider
    if provider not in SUPPORTED_PROVIDERS:
        raise LLMConfigError(f"LLM_PROVIDER must be one of {SUPPORTED_PROVIDERS}")
    if not settings.llm_api_key:
        raise LLMConfigError("LLM_API_KEY is not set")
    if settings.llm_base_url and not re.match(r"https://|http://(?:localhost|127\.0\.0\.1)(?:[:/]|$)", settings.llm_base_url):
        raise LLMConfigError("LLM_BASE_URL must use https, except on localhost")
    if not settings.llm_model:
        raise LLMConfigError("LLM_MODEL is not set")

    common = dict(
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        base_url=settings.llm_base_url,
        temperature=settings.llm_temperature,
    )
    if provider == "openai":
        try:
            return OpenAIClient(structured_output=settings.llm_structured_output, **common)
        except ValueError as exc:
            raise LLMConfigError(str(exc)) from exc
    if provider == "anthropic":
        return AnthropicClient(max_output_tokens=settings.llm_max_output_tokens, **common)
    return GeminiClient(max_output_tokens=settings.llm_max_output_tokens, **common)


def get_llm_client() -> LLMClient:
    """FastAPI dependency. A misconfigured provider surfaces as a safe PROVIDER_UNAVAILABLE
    error at request time (so /health keeps working) without echoing configuration details."""
    try:
        return create_llm_client(get_settings())
    except LLMConfigError as exc:
        raise ApiError(ErrorCode.PROVIDER_UNAVAILABLE) from exc


def get_llm_provider() -> Callable[[], LLMClient]:
    """FastAPI dependency returning a *lazy* client factory.

    The client is built inside the route only after the request body has passed validation,
    so invalid input always yields INVALID_INPUT, never a provider-configuration error.
    """
    return get_llm_client
