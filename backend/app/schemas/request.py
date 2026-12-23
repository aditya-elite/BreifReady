"""Strict input validation for POST /analyze.

CRITICAL: the submitted text is validated but NEVER modified (no strip, no re-encode,
no line-ending normalisation). The exact string received is the exact string that is
indexed for evidence offsets.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, field_validator

from app.config import get_settings
from app.schemas.common import ProjectType

# Control characters rejected: \x00-\x08, \x0b, \x0c, \x0e-\x1f, \x7f.
# Allowed whitespace controls: \t (\x09), \n (\x0a), \r (\x0d).
_DISALLOWED_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# A Python str holding a code point in the surrogate range is an unpaired UTF-16 surrogate
# (valid pairs are already combined into a single code point by the JSON parser).
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def validate_text_content(text: str, *, min_chars: int, max_chars: int) -> None:
    """Raise ValueError with a safe, user-facing message if `text` is not acceptable.

    Messages never echo the submitted text.
    """
    if _SURROGATE_RE.search(text):
        raise ValueError("Text contains unpaired UTF-16 surrogate characters")
    if _DISALLOWED_CONTROL_RE.search(text):
        raise ValueError("Text contains disallowed control characters")
    if not text.strip():
        raise ValueError("Text must not be empty or whitespace-only")
    length = len(text)
    if length > max_chars:
        raise ValueError(f"Text is too long ({length} characters; maximum is {max_chars})")
    # Minimum is measured on the raw text length, as the spec states, but whitespace-only
    # padding must not satisfy it, so the non-whitespace length is checked as well.
    if length < min_chars or len(text.strip()) < min_chars:
        raise ValueError(f"Text is too short (minimum is {min_chars} characters)")


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    text: str
    project_type_override: ProjectType | None = None

    @field_validator("text", mode="after")
    @classmethod
    def _check_text(cls, value: str) -> str:
        settings = get_settings()
        validate_text_content(value, min_chars=settings.min_chars, max_chars=settings.max_chars)
        return value  # returned untouched
