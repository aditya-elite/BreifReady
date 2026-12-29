"""Environment-driven settings. Read once, cached; tests may call get_settings.cache_clear()."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:  # fail loudly at startup, not mid-request
        raise RuntimeError(f"Environment variable {name} must be an integer") from exc


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be a number") from exc


def _temperature(raw: str | None) -> float | None:
    """Low temperature only (0.0-0.1). Empty string or 'none' omits the parameter."""
    if raw is None:
        return 0.0
    raw = raw.strip().lower()
    if raw in ("", "none", "omit"):
        return None
    try:
        return min(max(float(raw), 0.0), 0.1)
    except ValueError as exc:
        raise RuntimeError("Environment variable LLM_TEMPERATURE must be a number between 0 and 0.1, or 'none'") from exc


def _origins(raw: str) -> list[str]:
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


@dataclass(frozen=True)
class Settings:
    # LLM provider
    llm_provider: str = "openai"  # openai | anthropic | gemini
    llm_model: str = ""
    llm_api_key: str = ""
    # Optional base URL so OpenAI-compatible providers can be used with the OpenAI adapter.
    llm_base_url: str = ""
    # None = omit the parameter (some newer models reject non-default temperatures).
    llm_temperature: float | None = 0.0
    llm_timeout_s: float = 30.0
    llm_max_output_tokens: int = 4096
    # How the OpenAI-compatible adapter asks for JSON:
    #   json_schema (native strict schema) | json_object (JSON mode + schema in prompt) | none
    llm_structured_output: str = "json_schema"

    # Input limits
    min_chars: int = 10
    max_chars: int = 8000
    max_body_bytes: int = 32 * 1024

    # Rate limiting
    rate_limit_per_minute: int = 5
    rate_limit_per_day: int = 50

    # CORS
    allowed_origins: list[str] = field(default_factory=list)


def _validated(settings: Settings) -> Settings:
    """Stop at startup on a value that would fail, or quietly weaken a limit, in the middle of a request.

    Provider settings are checked when the provider is first used, so /health and the rule-based
    features keep working without them."""
    problems = []
    if not 1 <= settings.llm_timeout_s <= 300:
        problems.append("LLM_TIMEOUT_S must be between 1 and 300")
    for name, value in (("LLM_MAX_OUTPUT_TOKENS", settings.llm_max_output_tokens), ("MIN_CHARS", settings.min_chars), ("MAX_BODY_BYTES", settings.max_body_bytes),
                        ("RATE_LIMIT_PER_MINUTE", settings.rate_limit_per_minute), ("RATE_LIMIT_PER_DAY", settings.rate_limit_per_day)):
        if value < 1:
            problems.append(f"{name} must be at least 1")
    if settings.max_chars < settings.min_chars:
        problems.append("MAX_CHARS must not be smaller than MIN_CHARS")
    if any(not re.fullmatch(r"https?://[^/*\s]+", origin) for origin in settings.allowed_origins):
        problems.append("ALLOWED_ORIGINS must list exact origins such as https://app.example.com, without wildcards or paths")
    if problems:
        raise RuntimeError("Invalid configuration: " + "; ".join(problems))
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return _validated(Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "openai").strip().lower(),
        llm_model=os.getenv("LLM_MODEL", "").strip(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "").strip().rstrip("/"),
        llm_temperature=_temperature(os.getenv("LLM_TEMPERATURE")),
        llm_timeout_s=_float("LLM_TIMEOUT_S", 30.0),
        llm_max_output_tokens=_int("LLM_MAX_OUTPUT_TOKENS", 4096),
        llm_structured_output=os.getenv("LLM_STRUCTURED_OUTPUT", "json_schema").strip().lower(),
        min_chars=_int("MIN_CHARS", 10),
        max_chars=_int("MAX_CHARS", 8000),
        max_body_bytes=_int("MAX_BODY_BYTES", 32 * 1024),
        rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", 5),
        rate_limit_per_day=_int("RATE_LIMIT_PER_DAY", 50),
        allowed_origins=_origins(os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")),
    ))
