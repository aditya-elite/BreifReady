"""brief_builder.py and checklists.py: deterministic assembly."""
from __future__ import annotations

from app.schemas.common import DISCLAIMER, DeliverableTag, Priority, ProjectType, Status
from app.schemas.llm_output import LLMDeliverable, LLMQuestion
from app.schemas.response import AnalyzeResponse
from app.services.brief_builder import asks_from_checklist, build_brief, build_deliverables, build_questions
from app.services.checklists import (
    CHECKLISTS,
    VAGUE_TERMS,
    checklist_keys,
    reconcile_checklist,
)
from app.services.verifier import verify_requirements

from .conftest import SAMPLE_TEXT, llm_req


def sample_requirements():
    items = [
        llm_req(id="R1", title="Website development", evidence=[{"quote": "Build a modern website"}]),
        llm_req(id="R2", title="Login functionality", evidence=[{"quote": "login functionality"}]),
        llm_req(id="R3", title="Admin dashboard", evidence=[{"quote": "admin dashboard"}]),
        llm_req(id="R4", title="Visual design", status="UNCLEAR", evidence=[{"quote": "modern"}],
                vague_term="modern", clarification_needed="Style, reference sites, colours"),
        llm_req(id="R5", title="Delivery deadline", status="UNCLEAR", evidence=[{"quote": "ASAP"}],
                vague_term="ASAP", clarification_needed="Exact date and any fixed milestone", checklist_key="deadline"),
        llm_req(id="R6", title="Number of pages", status="MISSING", evidence=None,
                why_relevant="Directly affects scope and effort", checklist_key="pages"),
    ]
    return verify_requirements(SAMPLE_TEXT, items, known_checklist_keys=checklist_keys(ProjectType.WEBSITE_WITH_LOGIN))


# ---------------------------------------------------------------- brief


def test_brief_matches_proposal_format():
    brief = build_brief(ProjectType.WEBSITE_WITH_LOGIN, sample_requirements())
    assert brief.confirmed_scope == ["Website development", "Login functionality", "Admin dashboard"]
    assert brief.to_be_confirmed == [
        'Visual design: "modern" \u2014 Style, reference sites, colours',
        'Delivery deadline: "ASAP" \u2014 Exact date and any fixed milestone',
        "Number of pages: not stated",
    ]
    assert brief.disclaimer == DISCLAIMER
    assert "Website with login" in brief.project_overview
    assert "Website development, Login functionality, Admin dashboard" in brief.project_overview


def test_overview_never_mentions_unclear_or_missing_items():
    brief = build_brief(ProjectType.WEBSITE, sample_requirements())
    for title in ("Visual design", "Delivery deadline", "Number of pages"):
        assert title not in brief.project_overview


def test_overview_when_nothing_confirmed_and_when_no_requirements():
    only_unclear = [r for r in sample_requirements() if r.status == Status.UNCLEAR]
    assert "Nothing could be confirmed" in build_brief(ProjectType.WEBSITE, only_unclear).project_overview
    empty = build_brief(ProjectType.GENERAL_SOFTWARE, [])
    assert "No project requirements" in empty.project_overview
    assert empty.confirmed_scope == [] and empty.to_be_confirmed == []


def test_brief_is_deterministic():
    a = build_brief(ProjectType.WEBSITE, sample_requirements())
    b = build_brief(ProjectType.WEBSITE, sample_requirements())
    assert a == b


# ---------------------------------------------------------------- deliverables


def test_confirmed_deliverable_retagged_when_its_requirement_is_demoted():
    reqs = verify_requirements(
        SAMPLE_TEXT,
        [llm_req(id="R1", title="Payments", evidence=[{"quote": "Stripe checkout"}])],  # invented
    )
    assert reqs[0].status == Status.UNCLEAR
    out = build_deliverables(reqs, [LLMDeliverable(item="Payment module", requirement_id="R1", tag="confirmed")])
    assert out[0].tag == DeliverableTag.SUGGESTED
    assert out[0].requirement_id == "R1"


def test_deliverables_confirmed_first_ids_sequential_and_deduped():
    reqs = sample_requirements()
    drafted = [
        LLMDeliverable(item="Hosting setup", requirement_id=None, tag="suggested"),
        LLMDeliverable(item="Website build", requirement_id="R1", tag="confirmed"),
        LLMDeliverable(item="website build", requirement_id="R1", tag="confirmed"),  # duplicate
        LLMDeliverable(item="Login module", requirement_id="R2", tag="confirmed"),
    ]
    out = build_deliverables(reqs, drafted)
    assert [d.id for d in out] == ["D1", "D2", "D3"]
    assert [d.tag for d in out] == ["confirmed", "confirmed", "suggested"]
    assert [d.item for d in out] == ["Website build", "Login module", "Hosting setup"]


def test_confirmed_deliverable_without_link_is_suggested():
    out = build_deliverables(sample_requirements(), [LLMDeliverable(item="Extra", requirement_id=None, tag="confirmed")])
    assert out[0].tag == DeliverableTag.SUGGESTED


def test_deliverable_with_unknown_requirement_loses_the_link():
    # LLMOutput already rejects dangling ids; build_deliverables is defensive after id remapping.
    out = build_deliverables(sample_requirements(), [LLMDeliverable(item="X", requirement_id="R9", tag="suggested")])
    assert out[0].requirement_id is None


# ---------------------------------------------------------------- questions


def test_questions_sorted_by_priority_and_renumbered():
    reqs = sample_requirements()
    drafted = [
        LLMQuestion(id="Q1", text="How many pages?", priority="MEDIUM", requirement_ids=["R6"]),
        LLMQuestion(id="Q2", text="What is the exact delivery date?", priority="HIGH", requirement_ids=["R5"]),
        LLMQuestion(id="Q3", text="What style?", priority="LOW", requirement_ids=["R4"]),
    ]
    qs = build_questions(reqs, drafted, {})
    assert [(q.id, q.priority) for q in qs] == [("Q1", "HIGH"), ("Q2", "MEDIUM"), ("Q3", "LOW")]
    assert qs[0].requirement_ids == ["R5"]


def test_every_open_item_gets_a_question():
    reqs = sample_requirements()
    qs = build_questions(reqs, [], {})
    asked = {rid for q in qs for rid in q.requirement_ids}
    assert asked == {"R4", "R5", "R6"}  # CONFIRMED items are never asked about


def test_checklist_questions_used_as_fallback():
    reqs, _, by_req = reconcile_checklist(
        ProjectType.WEBSITE, sample_requirements(), {"R5": "deadline", "R6": "pages"}
    )
    qs = build_questions(reqs, [], asks_from_checklist(by_req))
    texts = [q.text for q in qs]
    assert "How many pages or main sections are expected, and what should each contain?" in texts
    assert all(q.priority in (Priority.HIGH, Priority.MEDIUM, Priority.LOW) for q in qs)


# ---------------------------------------------------------------- checklist reconciliation


def test_every_project_type_has_a_checklist_with_unique_keys():
    assert set(CHECKLISTS) == set(ProjectType)
    for pt, items in CHECKLISTS.items():
        keys = [e.item.key for e in items]
        assert len(keys) == len(set(keys)) >= 8, pt
        assert {"deadline", "budget", "acceptance_criteria"} <= set(keys), pt


def test_vague_lexicon_contains_required_seed_terms():
    for term in ("modern", "simple", "clean", "professional", "user-friendly", "fast", "ASAP", "quickly", "affordable", "premium"):
        assert term in VAGUE_TERMS


def test_reconcile_adds_every_uncovered_checklist_gap_as_missing():
    reqs = sample_requirements()
    out, remap, by_req = reconcile_checklist(
        ProjectType.WEBSITE_WITH_LOGIN, reqs, {"R5": "deadline", "R6": "pages"}
    )
    assert remap == {}
    added = out[len(reqs):]
    added_keys = {by_req[r.id].key for r in added}
    expected = checklist_keys(ProjectType.WEBSITE_WITH_LOGIN) - {"deadline", "pages"}
    assert added_keys == expected
    assert all(r.status == Status.MISSING and r.evidence is None and r.source == "checklist" for r in added)
    ids = [r.id for r in out]
    assert len(ids) == len(set(ids))
    assert all(int(r.id[1:]) > 6 for r in added)


def test_reconcile_is_complete_even_when_model_returns_nothing_for_the_checklist():
    out, _, _ = reconcile_checklist(ProjectType.ECOMMERCE, [], {})
    assert len(out) == len(CHECKLISTS[ProjectType.ECOMMERCE])
    assert all(r.status == Status.MISSING for r in out)


def test_reconcile_collapses_duplicate_missing_items_and_returns_remap():
    items = [
        llm_req(id="R1", title="Pages", status="MISSING", evidence=None, why_relevant="a", checklist_key="pages"),
        llm_req(id="R2", title="Page count", status="MISSING", evidence=None, why_relevant="b", checklist_key="pages"),
    ]
    reqs = verify_requirements(SAMPLE_TEXT, items, known_checklist_keys=checklist_keys(ProjectType.WEBSITE))
    out, remap, _ = reconcile_checklist(ProjectType.WEBSITE, reqs, {"R1": "pages", "R2": "pages"})
    assert remap == {"R2": "R1"}
    assert [r.id for r in out if r.title in ("Pages", "Page count")] == ["R1"]
    # a re-added id never collides with the dropped one
    assert "R2" not in [r.id for r in out]


def test_model_suggested_missing_items_are_kept_and_marked():
    items = [
        llm_req(id="R1", title="Multilingual support", status="MISSING", evidence=None,
                why_relevant="Affects content effort", checklist_key=None),
    ]
    reqs = verify_requirements(SAMPLE_TEXT, items, known_checklist_keys=checklist_keys(ProjectType.WEBSITE))
    out, _, _ = reconcile_checklist(ProjectType.WEBSITE, reqs, {})
    extra = next(r for r in out if r.title == "Multilingual support")
    assert extra.source == "model_suggested"
    assert sum(r.source == "checklist" for r in out if r.status == Status.MISSING) == len(CHECKLISTS[ProjectType.WEBSITE])


def test_unknown_checklist_key_does_not_suppress_a_gap():
    reqs = sample_requirements()
    out, _, by_req = reconcile_checklist(ProjectType.WEBSITE, reqs, {"R1": "not_a_real_key"})
    assert {by_req[r.id].key for r in out[len(reqs):]} == checklist_keys(ProjectType.WEBSITE)


def test_full_assembly_produces_a_valid_response():
    reqs = sample_requirements()
    reqs, remap, by_req = reconcile_checklist(
        ProjectType.WEBSITE_WITH_LOGIN, reqs, {"R5": "deadline", "R6": "pages"}
    )
    questions = build_questions(reqs, [], asks_from_checklist(by_req), remap)
    deliverables = build_deliverables(
        reqs, [LLMDeliverable(item="Website build", requirement_id="R1", tag="confirmed")], remap
    )
    resp = AnalyzeResponse(
        project_type=ProjectType.WEBSITE_WITH_LOGIN,
        requirements=reqs,
        questions=questions,
        deliverables=deliverables,
        brief=build_brief(ProjectType.WEBSITE_WITH_LOGIN, reqs),
    )
    assert len(resp.brief.confirmed_scope) == 3
    assert len(resp.brief.to_be_confirmed) == len(reqs) - 3
    assert all(r.status != Status.CONFIRMED or r.title in resp.brief.confirmed_scope for r in resp.requirements)
