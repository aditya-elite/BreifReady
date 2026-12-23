"""Optional, deterministic intelligence report. Never a client agreement."""
from pydantic import BaseModel, ConfigDict
from typing import Literal

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ConstraintRecord(Strict):
    id: str
    requirement_id: str
    metric: str
    comparator: str
    value: str
    unit: str
    canonical_value: str
    canonical_unit: str
    lower_bound: str | None = None
    upper_bound: str | None = None
    actors: list[str]
    phase: str
    quote: str
    evidence_start: int
    evidence_end: int

class Insight(Strict):
    requirement_id: str
    disposition: str
    category: str
    verification: str
    actors: list[str]
    phase: str
    evidence_source: Literal["submitted_request"] = "submitted_request"
    clarification_status: str
    condition_or_exception: str | None = None
    acceptance_proposal: str | None = None

class Node(Strict):
    id: str
    label: str
    kind: Literal["requirement","question","deliverable"]

class Edge(Strict):
    source: str
    target: str
    relation: Literal["depends_on","clarifies","implements"]
    inferred: bool
    rationale: str

class RankedQuestion(Strict):
    question_id: str
    score: int
    affected_requirements: list[str]
    rationale: str

class IntelligenceReport(Strict):
    verification_mode: str
    requirements: list[Insight]
    constraints: list[ConstraintRecord]
    nodes: list[Node]
    edges: list[Edge]
    priorities: list[RankedQuestion]
    blockers: list[str]
