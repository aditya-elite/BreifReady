"""Orchestration: validated request -> LLM -> schema validation -> evidence verification ->
checklist reconciliation -> deterministic brief -> final response validation.

Fail-closed by construction: the caller receives either a fully validated AnalyzeResponse or an
ApiError. Nothing partial, unverified or raw ever escapes, and no client text is logged here.
"""
from __future__ import annotations

import asyncio
import logging
import time
from functools import lru_cache

from pydantic import ValidationError

from app.config import Settings
from app.errors import ApiError
from app.llm.base import (
    LLMClient,
    LLMMalformedOutputError,
    LLMTimeoutError,
    LLMUnavailableError,
    LLMError,
)
from app.schemas.common import ErrorCode, Priority, ProjectType, Status
from app.schemas.llm_output import LLMEvidence, LLMRequirement
from app.schemas.response import Requirement
from app.schemas.llm_output import LLMOutput, summarize_validation_error
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalyzeResponse
from app.services import prompts
from app.services.ambiguity import classify
from app.services.brief_builder import Ask, ask_from_checklist, build_brief, build_deliverables, build_questions
from app.services.contradictions import Conflict, detect_conflicts, scope_warning
from app.services.checklists import checklist_keys, reconcile_checklist
from app.services.textnorm import normalise
from app.services.injection import contains_injection
from app.services.verifier import mark_exclusions, verify_requirements
from app.services.intelligence import build_intelligence
from app.services.scope_context import distinct_context
from app.services.nli import review as nli_review

logger = logging.getLogger("briefready.pipeline")

MAX_ATTEMPTS = 2  # one call + at most one bounded retry on malformed output
# The browser stops waiting after 75 s, so the second attempt only uses what is left of this.
TOTAL_BUDGET_S = 70.0
MIN_RETRY_S = 8.0
HARD_TIMEOUT_MARGIN_S = 2.0  # asyncio guard above the adapter's own HTTP timeout
NO_REQUIREMENTS_NOTICE = "No project requirements were found in the submitted text."
INJECTION_NOTICE = (
    "The request text appears to contain instructions aimed at the AI. They were treated as "
    "data; review the output for unexpected instructions."
)


@lru_cache(maxsize=1)
def llm_json_schema() -> dict:
    return LLMOutput.model_json_schema()


async def _call_llm(llm: LLMClient, system: str, user: str, timeout_s: float) -> dict:
    """One provider call with a hard timeout, mapped to safe API errors."""
    try:
        # Hard guard slightly above the adapter's own HTTP timeout.
        return await asyncio.wait_for(
            llm.analyze(system, user, llm_json_schema(), timeout_s), timeout=timeout_s + HARD_TIMEOUT_MARGIN_S
        )
    except (TimeoutError, LLMTimeoutError) as exc:
        raise ApiError(ErrorCode.PROVIDER_TIMEOUT) from exc
    except LLMMalformedOutputError:
        raise
    except (LLMUnavailableError, LLMError) as exc:
        raise ApiError(ErrorCode.PROVIDER_UNAVAILABLE) from exc


async def _get_valid_llm_output(request: AnalyzeRequest, llm: LLMClient, settings: Settings) -> LLMOutput:
    nonce = prompts.new_nonce()
    system = prompts.build_system_prompt(nonce, request.project_type_override)
    retry_summary: str | None = None
    started = time.monotonic()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        remaining = TOTAL_BUDGET_S - (time.monotonic() - started) - HARD_TIMEOUT_MARGIN_S
        if attempt > 1 and remaining < MIN_RETRY_S:
            logger.warning("llm_retry_skipped reason=time_budget")
            break
        user = prompts.build_user_prompt(request.text, nonce, retry_summary)
        try:
            raw = await _call_llm(llm, system, user, settings.llm_timeout_s if attempt == 1 else min(settings.llm_timeout_s, remaining))
            return LLMOutput.model_validate(raw)
        except LLMMalformedOutputError:
            retry_summary = "- The reply was not a single valid JSON object matching the schema."
            logger.warning("llm_output_rejected attempt=%d reason=malformed_json", attempt)
        except ValidationError as exc:
            retry_summary = summarize_validation_error(exc)
            logger.warning(
                "llm_output_rejected attempt=%d reason=schema errors=%d", attempt, exc.error_count()
            )
    raise ApiError(ErrorCode.INVALID_MODEL_OUTPUT)


def enrich_ambiguity(
    project_type: ProjectType, requirements: list[Requirement]
) -> tuple[list[Requirement], dict[str, Ask]]:
    """Context-aware ambiguity: for UNCLEAR (non-contradiction) items whose verified wording matches a rule,
    set the category, a project-specific clarification and a deterministic client question."""
    out: list[Requirement] = []
    asks: dict[str, Ask] = {}
    for req in requirements:
        if req.status == Status.UNCLEAR and not req.is_contradiction:
            quotes = " ".join(e.quote for e in (req.evidence or []) if e.backend.verified)
            amb = classify(req.vague_term, quotes, project_type) if quotes else None
            if req.reason=="Stated tentatively":
                asks[req.id]=Ask(f"Is “{req.title}” required for this release or only a suggestion?", "the proposed scope", Priority.MEDIUM, None)
            elif req.semantic_support.value=="weak" and not req.vague_term and req.clarification_needed:
                asks[req.id]=Ask(req.clarification_needed, req.title.lower(), Priority.HIGH if "date" in req.clarification_needed.lower() or "deadline" in req.clarification_needed.lower() else Priority.MEDIUM, None)
            elif amb is not None:
                req = req.model_copy(
                    update={
                        "ambiguity_category": amb.category,
                        "clarification_needed": amb.clarification,
                        "reason": req.reason or f"Mentioned, but \u201c{req.vague_term or quotes}\u201d is not specific enough to build from.",
                    }
                )
                asks[req.id] = Ask(amb.question, amb.topic, amb.priority, amb.group)
        out.append(req)
    return out, asks


def _mentions(req: Requirement, words: tuple[str, ...]) -> bool:
    quotes = " ".join(e.quote for e in (req.evidence or []))
    hay = normalise(f"{req.title} {quotes}")
    return any(w in hay for w in words)


def apply_conflicts(
    original: str,
    requirements: list[Requirement],
    key_by_req: dict[str, str | None],
    asks: dict[str, Ask],
) -> tuple[list[Requirement], dict[str, str]]:
    """Deterministic contradiction safety net. Both statements are preserved and the item is UNCLEAR.
    CONFIRMED items that the conflict makes unsafe are folded into it (never kept as agreed scope).
    Returns the new requirement list and an id remap for the folded items."""
    id_remap: dict[str, str] = {}
    for conflict in detect_conflicts(original):
        existing = next(
            (r for r in requirements if r.is_contradiction and _mentions(r, conflict.topic_words)), None
        )
        if existing is None:
            used = [int(r.id[1:]) for r in requirements]
            rid = f"R{max(used, default=0) + 1}"
            raw = LLMRequirement(
                id=rid,
                title=conflict.title,
                description="The request contains two statements that cannot both be true.",
                reason="Conflicting statements in the request; neither was chosen.",
                status=Status.UNCLEAR,
                evidence=[LLMEvidence(quote=q) for q in conflict.quotes],
                clarification_needed=conflict.clarification,
                is_contradiction=True,
            )
            (built,) = verify_requirements(original, [raw])
            if not built.is_contradiction:  # quotes could not be verified: do not invent a conflict
                continue
            existing = built
            requirements = [*requirements, existing]
        else:
            existing = existing.model_copy(update={"clarification_needed": conflict.clarification})
            requirements = [existing if r.id == existing.id else r for r in requirements]
        key_by_req[existing.id] = conflict.checklist_key
        asks[existing.id] = Ask(conflict.question, conflict.topic, Priority.HIGH, None)

        kept: list[Requirement] = []
        for r in requirements:
            # Fold standalone copies of a conflicting statement into the single
            # two-quote decision, including local UNCLEAR copies.
            if (r.id != existing.id and r.status==Status.UNCLEAR and not r.is_contradiction
                    and len(r.evidence or [])==1 and normalise(r.evidence[0].quote).strip(" .")==normalise(r.title).strip(" .")
                    and any(normalise(r.title).strip(" .")==normalise(q).strip(" .") for q in conflict.quotes)):
                id_remap[r.id]=existing.id
                asks.pop(r.id,None)
                continue
            if r.id != existing.id and r.status == Status.CONFIRMED and _mentions(r, conflict.topic_words) and not all(distinct_context(r.title+" "+" ".join(e.quote for e in (r.evidence or [])), q) for q in conflict.quotes):
                id_remap[r.id] = existing.id
                continue
            kept.append(r)
        requirements = kept
    warning=scope_warning(original)
    if warning:
        rid=f"R{max((int(r.id[1:]) for r in requirements),default=0)+1}"
        while rid in id_remap or rid in key_by_req:
            rid=f"R{int(rid[1:])+1}"
        question="Which listed features are essential for the first release, and which can wait?"
        item=LLMRequirement(id=rid,title="Scope warning",status=Status.UNCLEAR,
            reason="A small scope was requested alongside five or more features. Confirm priorities.",
            clarification_needed=question,evidence=[LLMEvidence(quote=q) for q in warning])
        requirements.append(verify_requirements(original,[item])[0])
        asks[rid]=Ask(question,"first-release priorities",Priority.HIGH,None)
    return requirements, id_remap


async def run_pipeline(request: AnalyzeRequest, llm: LLMClient, settings: Settings) -> AnalyzeResponse:
    out = await _get_valid_llm_output(request, llm, settings)
    return await finalize_analysis(request,out,analysis_mode="provider")

async def finalize_analysis(request: AnalyzeRequest, out: LLMOutput, *, analysis_mode: str = "provider", local_omissions=None) -> AnalyzeResponse:
    """Shared validation and assembly. Local rules never invoke an external provider or NLI."""
    original=request.text
    project_type = request.project_type_override or out.project_type
    overridden = request.project_type_override is not None

    notice: str | None = out.notice if analysis_mode=="local_rules" else None
    mode = "local_rules_only" if analysis_mode=="local_rules" else "deterministic_only"
    if out.requirements or detect_conflicts(original) or scope_warning(original):
        # 1) quote existence + semantic support
        verified = verify_requirements(
            original, out.requirements, known_checklist_keys=checklist_keys(project_type)
        )
        if analysis_mode!="local_rules":
            verified, mode = await asyncio.to_thread(nli_review, verified)
        key_by_req = {r.id: r.checklist_key for r in out.requirements}
        # 2) context-aware ambiguity
        verified, asks = enrich_ambiguity(project_type, verified)
        # 3) contradictions (model-flagged ones are kept; clear-cut ones are added deterministically)
        verified, conflict_remap = apply_conflicts(original, verified, key_by_req, asks)
        verified = mark_exclusions(original, verified)
        for r in verified:
            if r.is_exclusion:
                asks.pop(r.id, None)
        # 4) relevant missing information
        requirements, id_remap, checklist_by_req = reconcile_checklist(
            project_type, verified, key_by_req, text=original
        )
        id_remap = {**id_remap, **conflict_remap}
        excluded = {r.id for r in requirements if r.is_exclusion}
        for rid, item in checklist_by_req.items():
            if rid not in asks and rid not in excluded:
                asks[rid] = ask_from_checklist(item)
    else:
        # Non-project text: nothing to verify and no checklist gaps to invent.
        requirements, id_remap, asks = [], {}, {}
        notice = (out.notice or "").strip() or NO_REQUIREMENTS_NOTICE

    if analysis_mode=="local_rules":
        local_notice="Local rules analysis: no AI provider used. Limited pattern coverage; review omissions and all scope before sharing."
        notice=f"{notice} {local_notice}" if notice else local_notice
    # The model may miss it, so the text is always checked here as well.
    injected = out.prompt_injection_detected or contains_injection(original)
    if injected:
        notice = f"{notice} {INJECTION_NOTICE}" if notice else INJECTION_NOTICE

    try:
        questions = build_questions(requirements, out.questions, asks, id_remap)
        deliverables = build_deliverables(requirements, out.deliverables, id_remap, original)
        return AnalyzeResponse(
            project_type=project_type,
            analysis_mode=analysis_mode,
            project_type_overridden=overridden,
            prompt_injection_detected=injected,
            notice=notice,
            local_omissions=local_omissions,
            requirements=requirements,
            questions=questions,
            deliverables=deliverables,
            intelligence=build_intelligence(requirements, questions, deliverables, mode),
            brief=build_brief(project_type, requirements),
        )
    except ValidationError as exc:
        # An invariant was violated after verification: fail closed, never return a partial result.
        logger.error("final_validation_failed errors=%d", exc.error_count())
        raise ApiError(ErrorCode.INVALID_MODEL_OUTPUT) from exc
