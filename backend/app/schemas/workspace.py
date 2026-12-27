"""Request schemas for the workspace endpoints. All client text is treated as untrusted data."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import get_settings
from app.schemas.request import validate_text_content


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Mode = Literal["rules", "ai"]


class MessageRequest(_Strict):
    text: str
    mode: Mode = "rules"

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        validate_text_content(value, min_chars=2, max_chars=get_settings().max_chars)
        return value


class RegisterItem(_Strict):
    key: str = Field(pattern=r"^[A-Za-z0-9-]{1,24}$")
    title: str = Field(min_length=1, max_length=600)
    status: Literal["CONFIRMED", "UNCLEAR", "MISSING"]
    quotes: list[str] = Field(default_factory=list, max_length=8)


class ReconcileRequest(MessageRequest):
    requirements: list[RegisterItem] = Field(max_length=80)


class TestableItem(_Strict):
    key: str = Field(pattern=r"^[A-Za-z0-9-]{1,24}$")
    title: str = Field(min_length=1, max_length=600)
    description: str | None = Field(default=None, max_length=600)
    evidence: list[str] = Field(default_factory=list, max_length=8)


class GenerateTestsRequest(_Strict):
    requirements: list[TestableItem] = Field(min_length=1, max_length=80)
    mode: Mode = "rules"
