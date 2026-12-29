"""Deterministic assembly of the brief, deliverables and question set.

Nothing here calls an LLM. Confirmed scope comes only from verified CONFIRMED requirements;
everything UNCLEAR or MISSING goes under "To be confirmed".
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.schemas.common import (
    DISCLAIMER,
    PRIORITY_ORDER,
    PROJECT_TYPE_LABELS,
    DeliverableTag,
    Priority,
    ProjectType,
    Status,
)
from app.schemas.llm_output import LLMDeliverable, LLMQuestion
from app.schemas.response import Brief, Deliverable, Question, Requirement
from app.services.checklists import ChecklistItem
from app.services.verifier import normalise
from app.services.semantics import check_semantic_support
from app.services.scope_safety import scope_risk
from app.schemas.common import SemanticSupport


def _verified_quotes(req: Requirement) -> list[str]:
    return [e.quote for e in (req.evidence or []) if e.backend.verified]


def to_be_confirmed_line(req: Requirement) -> str:
    """One 'To be confirmed' line for an UNCLEAR or MISSING requirement."""
    if req.status == Status.MISSING:
        return f"{req.title}: not stated"
    if req.status != Status.UNCLEAR:
        raise ValueError("only UNCLEAR and MISSING requirements belong under To be confirmed")

    clarification = (req.clarification_needed or "").strip()
    verified = _verified_quotes(req)
    if req.is_contradiction and verified:
        quoted = " / ".join(f'"{q}"' for q in verified[:3])
        return f"{req.title}: conflicting statements {quoted} \u2014 {clarification}"

    term = req.vague_term or (verified[0] if verified else None)
    if term:
        return f'{req.title}: "{term}" \u2014 {clarification}'
    # No verified wording to show (for example a demoted item): never print an unverified quote.
    return f"{req.title}: quote unverified \u2014 {clarification}"


def conflict_line(req: Requirement) -> str:
    """One explicit 'Conflicts' line for a contradictory requirement (both statements shown)."""
    quotes = " vs ".join(f'"{q}"' for q in _verified_quotes(req)[:3])
    clarification = (req.clarification_needed or "").strip()
    return f"{req.title}: {quotes} \u2014 {clarification}" if quotes else f"{req.title} \u2014 {clarification}"


def build_brief(project_type: ProjectType, requirements: Sequence[Requirement]) -> Brief:
    label = PROJECT_TYPE_LABELS[project_type]
    confirmed = [r for r in requirements if r.status == Status.CONFIRMED]
    open_items = [r for r in requirements if r.status != Status.CONFIRMED]

    if not requirements:
        overview = "No project requirements were found in the submitted text."
    elif confirmed:
        titles = ", ".join(r.title for r in confirmed)
        overview = f"{label} project. Confirmed from the client's request: {titles}."
    else:
        overview = (
            f"{label} project. Nothing could be confirmed from the client's request; "
            "see To be confirmed."
        )

    unclear = [r for r in open_items if r.status == Status.UNCLEAR and not r.is_exclusion]
    missing = [r for r in open_items if r.status == Status.MISSING]
    return Brief(
        project_overview=overview,
        confirmed_scope=[r.title for r in confirmed],
        to_be_confirmed=[to_be_confirmed_line(r) for r in (*unclear, *missing)],
        conflicts=[conflict_line(r) for r in unclear if r.is_contradiction],
        exclusions=[r.title for r in open_items if r.is_exclusion],
        disclaimer=DISCLAIMER,
    )


def remap_ids(ids: Iterable[str], id_remap: dict[str, str]) -> list[str]:
    """Apply a duplicate-collapse remap, preserving order and removing repeats."""
    out: list[str] = []
    for rid in ids:
        rid = id_remap.get(rid, rid)
        if rid not in out:
            out.append(rid)
    return out


def build_deliverables(
    requirements: Sequence[Requirement],
    drafted: Sequence[LLMDeliverable],
    id_remap: dict[str, str] | None = None,
    original: str | None = None,
) -> list[Deliverable]:
    """Enforce deliverable tags against the VERIFIED requirements.

    A deliverable stays "confirmed" only if it links to a requirement that is still CONFIRMED
    after verification. Anything else is re-tagged "suggested" (requires client approval).
    """
    id_remap = id_remap or {}
    by_id = {r.id: r for r in requirements}
    seen: set[tuple[str, DeliverableTag]] = set()
    staged: list[tuple[str, str | None, DeliverableTag]] = []

    for d in drafted:
        rid = id_remap.get(d.requirement_id, d.requirement_id) if d.requirement_id else None
        if rid is not None and rid not in by_id:
            rid = None
        tag = d.tag
        if tag == DeliverableTag.CONFIRMED and not (rid and by_id[rid].status == Status.CONFIRMED and check_semantic_support(d.item, None, _verified_quotes(by_id[rid])) == SemanticSupport.SUPPORTED and not scope_risk(d.item,None,_verified_quotes(by_id[rid]),original)):
            tag = DeliverableTag.SUGGESTED
        key = (normalise(d.item).strip(), tag)
        if key in seen:
            continue
        seen.add(key)
        staged.append((d.item, rid, tag))

    staged.sort(key=lambda t: 0 if t[2] == DeliverableTag.CONFIRMED else 1)  # stable
    return [
        Deliverable(id=f"D{i}", item=item, requirement_id=rid, tag=tag)
        for i, (item, rid, tag) in enumerate(staged, start=1)
    ]


@dataclass(frozen=True)
class Ask:
    """A deterministic client question attached to a requirement (from ambiguity rules, a detected
    conflict or a checklist item)."""

    text: str
    topic: str | None
    priority: Priority
    group: str | None = None


def ask_from_checklist(item: ChecklistItem) -> Ask:
    return Ask(item.question, item.topic, item.priority, item.group)


def asks_from_checklist(by_req: dict[str, ChecklistItem]) -> dict[str, Ask]:
    return {rid: ask_from_checklist(item) for rid, item in by_req.items()}


def build_questions(
    requirements: Sequence[Requirement],
    drafted: Sequence[LLMQuestion],
    asks_by_req: dict[str, Ask],
    id_remap: dict[str, str] | None = None,
) -> list[Question]:
    """One question per open decision, with no duplicates.

    Precedence per UNCLEAR/MISSING requirement: deterministic ask (ambiguity rule, conflict or checklist)
    > the model's drafted question > generic fallback. Asks that share a `group` (for example the
    deadline and the milestones) become ONE question covering all their requirements; identical text is
    merged too. Sorted by priority, numbered Q1..Qn.
    """
    id_remap = id_remap or {}
    by_id = {r.id: r for r in requirements}
    # An exclusion is already decided, so nothing is asked about it.
    open_ids = [r.id for r in requirements if r.status != Status.CONFIRMED and not r.is_exclusion]

    # (priority, text, topic, group, requirement ids)
    staged: list[list] = []
    group_slot: dict[str, list] = {}
    text_slot: dict[str, list] = {}

    def add(priority: Priority, text: str, topic: str | None, group: str | None, rids: list[str]) -> None:
        key = normalise(text).strip()
        slot = group_slot.get(group) if group else None
        slot = slot or text_slot.get(key)
        if slot is not None:
            for rid in rids:
                if rid not in slot[4]:
                    slot[4].append(rid)
            if PRIORITY_ORDER[priority] < PRIORITY_ORDER[slot[0]]:
                slot[0] = priority
            return
        slot = [priority, text, topic, group, list(rids)]
        staged.append(slot)
        text_slot[key] = slot
        if group:
            group_slot[group] = slot

    handled: set[str] = set()
    for rid in open_ids:
        ask = asks_by_req.get(rid)
        if ask is not None:
            add(ask.priority, ask.text, ask.topic, ask.group, [rid])
            handled.add(rid)

    for q in drafted:
        rids = [rid for rid in remap_ids(q.requirement_ids, id_remap) if rid in by_id and rid in open_ids]
        rids = [rid for rid in rids if rid not in handled]
        if not rids:
            continue
        add(q.priority, q.text, q.topic, None, rids)
        handled.update(rids)

    for rid in open_ids:
        if rid in handled:
            continue
        req = by_id[rid]
        if req.status == Status.UNCLEAR:
            detail = (req.clarification_needed or req.title).rstrip(".")
            add(Priority.MEDIUM, f"Please clarify \u201c{req.title}\u201d: {detail}.", req.title.lower(), None, [rid])
        else:
            add(Priority.MEDIUM, f"Could you provide details on: {req.title}?", req.title.lower(), None, [rid])

    staged.sort(key=lambda s: PRIORITY_ORDER[s[0]])  # stable
    return [
        Question(id=f"Q{i}", text=text, priority=priority, topic=topic, requirement_ids=rids)
        for i, (priority, text, topic, _group, rids) in enumerate(staged, start=1)
    ]
