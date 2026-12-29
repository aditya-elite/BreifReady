"""Final, verified API response schema (the shared contract with the frontend).

Every `backend` object here is created by Python code. Nothing in this module is ever
populated from raw LLM output without passing through the verifier.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.intelligence import IntelligenceReport

from app.schemas.common import (
    DELIVERABLE_ID_RE,
    DISCLAIMER,
    QUESTION_ID_RE,
    REQUIREMENT_ID_RE,
    SCHEMA_VERSION,
    SemanticSupport,
    VerificationStatus,
    DeliverableTag,
    ErrorCode,
    Priority,
    ProjectType,
    RequirementSource,
    Status,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Occurrence(_Strict):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    matched_text: str

    @model_validator(mode="after")
    def _ordered(self) -> "Occurrence":
        if self.end <= self.start:
            raise ValueError("occurrence end must be greater than start")
        return self


class BackendEvidence(_Strict):
    """Verification result for one quote. Offsets are UTF-16 code units into the exact
    string the browser submitted (JavaScript `String.prototype.slice` compatible)."""

    verified: bool
    unit: Literal["utf16"] = "utf16"
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    matched_text: str | None = None
    multiple_matches: bool = False
    # Every occurrence of the quote that passed the offset self-check (capped). The first entry
    # is the primary match; the frontend lets the user step through them.
    occurrences: list[Occurrence] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "BackendEvidence":
        if self.occurrences and not self.verified:
            raise ValueError("an unverified quote cannot have occurrences")
        has_pos = self.start is not None or self.end is not None or self.matched_text is not None
        if has_pos:
            if not self.verified:
                raise ValueError("an unverified quote cannot carry offsets")
            if self.start is None or self.end is None or self.matched_text is None:
                raise ValueError("start, end and matched_text must be set together")
            if self.end <= self.start:
                raise ValueError("end must be greater than start")
        if not self.verified and self.multiple_matches:
            raise ValueError("an unverified quote cannot have multiple matches")
        return self


class Evidence(_Strict):
    quote: str = Field(min_length=1)
    backend: BackendEvidence


class VerificationCheck(_Strict):
    check: Literal["source_evidence","scope_constraints","lexical_support","local_nli","description_removed"]
    result: Literal["passed","failed","partial","skipped","inconclusive"]
    reason: str

class Requirement(_Strict):
    id: str
    title: str = Field(min_length=1)
    description: str | None = None
    reason: str | None = None
    status: Status
    evidence: list[Evidence] | None = None
    vague_term: str | None = None
    clarification_needed: str | None = None
    why_relevant: str | None = None
    source: RequirementSource | None = None  # MISSING items only
    verification_warning: str | None = None
    demoted: bool = False
    is_contradiction: bool = False
    # The client plainly refused this ("no mobile app"). Kept out of confirmed scope, but not an open question.
    is_exclusion: bool = False
    semantic_support: SemanticSupport = SemanticSupport.NOT_APPLICABLE
    # Derived from the evidence by `_derive_status`; callers never set it by hand.
    verification_status: VerificationStatus | None = None
    # Deterministic ambiguity category for UNCLEAR items (e.g. "visual_design", "timeline").
    ambiguity_category: str | None = None
    verification_checks: list[VerificationCheck] = Field(default_factory=list)

    @model_validator(mode="after")
    def _derive_status(self) -> "Requirement":
        if self.status == Status.MISSING:
            self.verification_status = VerificationStatus.NOT_APPLICABLE
            return self
        evidence = self.evidence or []
        verified = [e for e in evidence if e.backend.verified]
        if not verified:
            self.verification_status = VerificationStatus.UNVERIFIED
        elif self.demoted or self.semantic_support == SemanticSupport.WEAK:
            self.verification_status = VerificationStatus.NEEDS_REVIEW
        elif len(verified) < len(evidence) or (self.status == Status.CONFIRMED and self.verification_warning):
            self.verification_status = VerificationStatus.PARTIALLY_VERIFIED
        else:
            self.verification_status = VerificationStatus.VERIFIED
        return self

    @model_validator(mode="after")
    def _cross_field(self) -> "Requirement":
        if not REQUIREMENT_ID_RE.match(self.id):
            raise ValueError(f"invalid requirement id: {self.id}")
        if self.status == Status.CONFIRMED and self.semantic_support == SemanticSupport.WEAK:
            raise ValueError(f"{self.id}: an item with weak semantic support cannot be CONFIRMED")
        if self.status == Status.UNCLEAR and self.semantic_support == SemanticSupport.WEAK and not self.verification_warning:
            raise ValueError(f"{self.id}: a semantically weak item requires a verification_warning")
        if self.status == Status.MISSING:
            if self.evidence is not None:
                raise ValueError(f"{self.id}: MISSING items must not carry evidence")
            if not self.why_relevant:
                raise ValueError(f"{self.id}: MISSING items require why_relevant")
            if self.source is None:
                raise ValueError(f"{self.id}: MISSING items require a source")
            if self.demoted or self.is_contradiction or self.is_exclusion:
                raise ValueError(f"{self.id}: MISSING items cannot be demoted, exclusions or contradictions")
            return self

        if self.source is not None:
            raise ValueError(f"{self.id}: source is only valid on MISSING items")
        if not self.evidence:
            raise ValueError(f"{self.id}: {self.status.value} items require non-empty evidence")

        if self.status == Status.CONFIRMED:
            if self.demoted:
                raise ValueError(f"{self.id}: a demoted item cannot be CONFIRMED")
            if self.is_exclusion:
                raise ValueError(f"{self.id}: an exclusion cannot be CONFIRMED")
            if self.is_contradiction:
                raise ValueError(f"{self.id}: a contradiction cannot be CONFIRMED")
            if not all(e.backend.verified for e in self.evidence):
                raise ValueError(f"{self.id}: CONFIRMED items require every quote to be verified")
        else:  # UNCLEAR
            if not self.clarification_needed:
                raise ValueError(f"{self.id}: UNCLEAR items require clarification_needed")
            any_unverified = any(not e.backend.verified for e in self.evidence)
            if (any_unverified or self.demoted) and not self.verification_warning:
                raise ValueError(f"{self.id}: unverified or demoted items require a verification_warning")
            if self.demoted and not any_unverified:
                raise ValueError(f"{self.id}: a demoted item must still carry its unverified quotes")
            if self.is_contradiction and len(self.evidence) < 2:
                raise ValueError(f"{self.id}: contradictions must retain both conflicting quotes")
        return self


class Question(_Strict):
    id: str
    text: str = Field(min_length=1)
    priority: Priority
    topic: str | None = None
    requirement_ids: list[str] = Field(min_length=1)


class Deliverable(_Strict):
    id: str
    item: str = Field(min_length=1)
    requirement_id: str | None = None
    tag: DeliverableTag


class Brief(_Strict):
    project_overview: str
    confirmed_scope: list[str]
    to_be_confirmed: list[str]
    # Explicitly highlighted contradictions (one line per conflicting requirement).
    conflicts: list[str] = Field(default_factory=list)
    # What the client said they do not want.
    exclusions: list[str] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER


class LocalOmission(Occurrence):
    reason: Literal["unsupported_pattern","clause_too_long","requirement_limit","injection_like_text","duplicate_clause"]

class AnalyzeResponse(_Strict):
    schema_version: Literal["1.1"] = SCHEMA_VERSION
    project_type: ProjectType
    analysis_mode: Literal["provider","local_rules","scripted_sample"] = "provider"
    project_type_overridden: bool = False
    prompt_injection_detected: bool = False
    notice: str | None = None
    local_omissions: list[LocalOmission] | None = None
    requirements: list[Requirement]
    questions: list[Question]
    deliverables: list[Deliverable]
    brief: Brief
    intelligence: IntelligenceReport | None = None

    @model_validator(mode="after")
    def _integrity(self) -> "AnalyzeResponse":
        if self.local_omissions is not None and self.analysis_mode != "local_rules":
            raise ValueError("local omissions are exclusive to local rules")
        req_ids = [r.id for r in self.requirements]
        if len(set(req_ids)) != len(req_ids):
            raise ValueError("duplicate requirement ids")
        q_ids = [q.id for q in self.questions]
        if len(set(q_ids)) != len(q_ids):
            raise ValueError("duplicate question ids")
        d_ids = [d.id for d in self.deliverables]
        if len(set(d_ids)) != len(d_ids):
            raise ValueError("duplicate deliverable ids")

        for q in self.questions:
            if not QUESTION_ID_RE.match(q.id):
                raise ValueError(f"invalid question id: {q.id}")
        for d in self.deliverables:
            if not DELIVERABLE_ID_RE.match(d.id):
                raise ValueError(f"invalid deliverable id: {d.id}")

        by_id = {r.id: r for r in self.requirements}
        for q in self.questions:
            dangling = [rid for rid in q.requirement_ids if rid not in by_id]
            if dangling:
                raise ValueError(f"{q.id} references unknown requirement ids: {dangling}")
        for d in self.deliverables:
            if d.requirement_id is not None and d.requirement_id not in by_id:
                raise ValueError(f"{d.id} references unknown requirement id {d.requirement_id}")
            if d.tag == DeliverableTag.CONFIRMED:
                linked = by_id.get(d.requirement_id) if d.requirement_id else None
                if linked is None or linked.status != Status.CONFIRMED:
                    raise ValueError(f"{d.id}: a confirmed deliverable must link to a CONFIRMED requirement")

        if not self.requirements and not (self.notice and self.notice.strip()):
            raise ValueError("a notice is required when there are no requirements")

        # The brief must be exactly the deterministic projection of the requirements:
        # only CONFIRMED items in scope, everything else under "To be confirmed".
        n_confirmed = sum(r.status == Status.CONFIRMED for r in self.requirements)
        excluded = [r.title for r in self.requirements if r.is_exclusion]
        n_open = len(self.requirements) - n_confirmed - len(excluded)
        if self.brief.confirmed_scope != [r.title for r in self.requirements if r.status == Status.CONFIRMED]:
            raise ValueError("brief.confirmed_scope must contain exactly the CONFIRMED requirements")
        if len(self.brief.to_be_confirmed) != n_open:
            raise ValueError("brief.to_be_confirmed must contain exactly the UNCLEAR and MISSING requirements")
        if self.brief.exclusions != excluded:
            raise ValueError("brief.exclusions must list exactly the requirements the client refused")
        n_conflicts = sum(r.is_contradiction for r in self.requirements)
        if len(self.brief.conflicts) != n_conflicts:
            raise ValueError("brief.conflicts must list exactly the contradictory requirements")
        if self.brief.disclaimer != DISCLAIMER:
            raise ValueError("brief.disclaimer must be the standard disclaimer")
        if self.intelligence:
            ids = {n.id for n in self.intelligence.nodes}
            expected = set(req_ids + q_ids + d_ids)
            if ids != expected or len(ids) != len(self.intelligence.nodes):
                raise ValueError("intelligence graph nodes do not match response")
            if any(e.source not in ids or e.target not in ids for e in self.intelligence.edges):
                raise ValueError("dangling intelligence graph edge")
            if {i.requirement_id for i in self.intelligence.requirements} != set(req_ids):
                raise ValueError("intelligence requirement insights must match response")
            if any(c.requirement_id not in by_id for c in self.intelligence.constraints):
                raise ValueError("unknown constraint requirement")
        return self


class ErrorBody(_Strict):
    code: ErrorCode
    message: str


class ErrorResponse(_Strict):
    error: ErrorBody
