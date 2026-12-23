"""Schema for the raw structured output requested from the LLM.

The LLM never produces offsets, `backend` objects, brief prose, or requirement sources.
`extra="ignore"` means any such fields a model volunteers are silently dropped rather than
trusted. Cross-field rules live here so a failure can be summarised and fed back on the
single bounded retry.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import (
    QUESTION_ID_RE,
    REQUIREMENT_ID_RE,
    DeliverableTag,
    Priority,
    ProjectType,
    Status,
)

MAX_REQUIREMENTS = 40
MAX_QUESTIONS = 40
MAX_DELIVERABLES = 40
MAX_QUOTES_PER_REQUIREMENT = 6


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class LLMEvidence(_Base):
    quote: str = Field(min_length=1, max_length=600)


class LLMRequirement(_Base):
    id: str
    title: str = Field(min_length=1, max_length=200)
    # One-sentence description of what the client wants (or what is unknown).
    description: str | None = Field(default=None, max_length=400)
    # Why the item got this classification, in one sentence.
    reason: str | None = Field(default=None, max_length=400)
    status: Status
    # null for MISSING; list of verbatim quotes for CONFIRMED / UNCLEAR.
    evidence: list[LLMEvidence] | None = Field(default=None, max_length=MAX_QUOTES_PER_REQUIREMENT)
    vague_term: str | None = Field(default=None, max_length=200)
    clarification_needed: str | None = Field(default=None, max_length=500)
    why_relevant: str | None = Field(default=None, max_length=500)
    # True only for UNCLEAR items whose evidence contains contradictory statements.
    is_contradiction: bool = False
    # Key of the project-type checklist item this requirement addresses (any status), or null.
    checklist_key: str | None = Field(default=None, max_length=64)

    @field_validator("id")
    @classmethod
    def _id_format(cls, v: str) -> str:
        if not REQUIREMENT_ID_RE.match(v):
            raise ValueError("requirement id must look like R1, R2, ...")
        return v

    @field_validator("title", "description", "reason", "vague_term", "clarification_needed", "why_relevant", mode="after")
    @classmethod
    def _strip_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @model_validator(mode="before")
    @classmethod
    def _strip_missing_evidence(cls, data: Any) -> Any:
        # MISSING items can never carry evidence. At this raw-LLM layer the evidence is
        # stripped (the item stays MISSING, the conservative outcome). The final response
        # schema REJECTS any MISSING item that carries evidence.
        if isinstance(data, dict) and data.get("status") == Status.MISSING.value:
            data = {**data, "evidence": None}
        return data

    @model_validator(mode="after")
    def _cross_field(self) -> "LLMRequirement":
        if not self.title:
            raise ValueError(f"{self.id}: title must not be blank")
        if self.status == Status.MISSING:
            if not self.why_relevant:
                raise ValueError(f"{self.id}: MISSING items require why_relevant")
            if self.is_contradiction:
                raise ValueError(f"{self.id}: MISSING items cannot be contradictions")
            return self
        if not self.evidence:
            raise ValueError(f"{self.id}: {self.status.value} items require at least one evidence quote")
        if any(not e.quote.strip() for e in self.evidence):
            raise ValueError(f"{self.id}: evidence quotes must not be blank")
        if self.status == Status.UNCLEAR and not self.clarification_needed:
            raise ValueError(f"{self.id}: UNCLEAR items require clarification_needed")
        if self.is_contradiction:
            if self.status != Status.UNCLEAR:
                raise ValueError(f"{self.id}: only UNCLEAR items can be contradictions")
            if len(self.evidence) < 2:
                raise ValueError(f"{self.id}: contradictions must retain both conflicting quotes")
        return self


class LLMQuestion(_Base):
    id: str
    text: str = Field(min_length=1, max_length=500)
    priority: Priority
    # Short noun phrase for the clarification message, e.g. "the expected number of pages".
    topic: str | None = Field(default=None, max_length=80)
    requirement_ids: list[str] = Field(min_length=1, max_length=10)

    @field_validator("id")
    @classmethod
    def _id_format(cls, v: str) -> str:
        if not QUESTION_ID_RE.match(v):
            raise ValueError("question id must look like Q1, Q2, ...")
        return v

    @field_validator("text")
    @classmethod
    def _strip_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question text must not be blank")
        return v


class LLMDeliverable(_Base):
    item: str = Field(min_length=1, max_length=300)
    requirement_id: str | None = None
    tag: DeliverableTag

    @field_validator("item")
    @classmethod
    def _strip_item(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("deliverable item must not be blank")
        return v


class LLMOutput(_Base):
    project_type: ProjectType
    prompt_injection_detected: bool = False
    # Short human-readable note, required when no requirements are returned.
    notice: str | None = Field(default=None, max_length=500)
    requirements: list[LLMRequirement] = Field(max_length=MAX_REQUIREMENTS)
    questions: list[LLMQuestion] = Field(default_factory=list, max_length=MAX_QUESTIONS)
    deliverables: list[LLMDeliverable] = Field(default_factory=list, max_length=MAX_DELIVERABLES)

    @model_validator(mode="after")
    def _integrity(self) -> "LLMOutput":
        req_ids = [r.id for r in self.requirements]
        if len(set(req_ids)) != len(req_ids):
            raise ValueError("duplicate requirement ids")
        q_ids = [q.id for q in self.questions]
        if len(set(q_ids)) != len(q_ids):
            raise ValueError("duplicate question ids")
        known = set(req_ids)
        for q in self.questions:
            missing = [rid for rid in q.requirement_ids if rid not in known]
            if missing:
                raise ValueError(f"{q.id} references unknown requirement ids: {missing}")
        for d in self.deliverables:
            if d.requirement_id is not None and d.requirement_id not in known:
                raise ValueError(f"deliverable '{d.item}' references unknown requirement id {d.requirement_id}")
        if not self.requirements and not (self.notice and self.notice.strip()):
            raise ValueError("a notice is required when no requirements are returned")
        return self


def summarize_validation_error(exc: Exception, *, limit: int = 8) -> str:
    """Compact, input-free error summary suitable for the one bounded retry.

    Pydantic's default messages can embed input values (client text); only the location and
    message are used here, and the result is truncated.
    """
    errors = getattr(exc, "errors", None)
    lines: list[str] = []
    if callable(errors):
        for err in errors()[:limit]:
            loc = ".".join(str(p) for p in err.get("loc", ())) or "(root)"
            msg = str(err.get("type", "invalid"))
            lines.append(f"- {loc}: {msg}")
        if len(errors()) > limit:
            lines.append(f"- ... and {len(errors()) - limit} more problems")
    else:
        lines.append("- validation failed; return the required schema")
    return "\n".join(lines)
