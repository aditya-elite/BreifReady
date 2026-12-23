"""Shared fixtures and builders for the BriefReady backend tests."""
from __future__ import annotations

import os

import pytest

# Deterministic settings for the whole suite; set before the app reads them.
os.environ.setdefault("MIN_CHARS", "10")
os.environ.setdefault("MAX_CHARS", "8000")
os.environ.setdefault("MAX_BODY_BYTES", "32768")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "5")
os.environ.setdefault("RATE_LIMIT_PER_DAY", "50")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173")
os.environ.setdefault("LLM_PROVIDER", "openai")
os.environ.setdefault("LLM_MODEL", "test-model")
os.environ.setdefault("LLM_API_KEY", "test-key")

from app.config import get_settings  # noqa: E402
from app.schemas.llm_output import LLMRequirement  # noqa: E402

SAMPLE_TEXT = "Build a modern website with login functionality and an admin dashboard. Complete it ASAP."


@pytest.fixture(autouse=True)
def _fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def llm_req(**kw) -> LLMRequirement:
    """Build a raw LLM requirement with sensible defaults for tests."""
    data = {"id": "R1", "title": "Item", "status": "CONFIRMED", "evidence": [{"quote": "x"}]}
    data.update(kw)
    return LLMRequirement.model_validate(data)
