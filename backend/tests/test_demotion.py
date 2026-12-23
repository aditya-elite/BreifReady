"""Verification enforcement and demotion rules."""
from __future__ import annotations

import pytest

from app.schemas.common import DEMOTION_WARNING, RequirementSource, Status
from app.schemas.llm_output import LLMOutput
from app.services.brief_builder import build_brief
from app.services.verifier import verify_requirements

from .conftest import SAMPLE_TEXT, llm_req


def test_confirmed_with_invented_quote_is_demoted_and_excluded_from_scope():
    items = [
        llm_req(id="R1", title="Website development", evidence=[{"quote": "Build a modern website"}]),
        llm_req(id="R2", title="Payment gateway", evidence=[{"quote": "integrate Stripe payments"}]),  # invented
    ]
    reqs = verify_requirements(SAMPLE_TEXT, items)

    ok, demoted = reqs
    assert ok.status == Status.CONFIRMED and ok.evidence[0].backend.verified
    assert demoted.status == Status.UNCLEAR
    assert demoted.demoted is True
    assert demoted.verification_warning == DEMOTION_WARNING
    assert demoted.evidence[0].backend.verified is False
    assert demoted.evidence[0].backend.start is None
    assert demoted.clarification_needed  # backend supplies a default so the item stays valid

    brief = build_brief("website", reqs)
    assert brief.confirmed_scope == ["Website development"]
    assert "Payment gateway" not in brief.confirmed_scope
    # It appears under To be confirmed without echoing the invented quote.
    line = next(l for l in brief.to_be_confirmed if l.startswith("Payment gateway"))
    assert "Stripe" not in line
    assert "unverified" in line


def test_demotion_keeps_model_clarification_when_provided():
    item = llm_req(
        title="Payments", evidence=[{"quote": "nope not here"}], clarification_needed="Which gateway?"
    )
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.demoted and req.clarification_needed == "Which gateway?"


def test_confirmed_with_partial_failure_keeps_only_verified_quotes():
    item = llm_req(
        title="Login", evidence=[{"quote": "login functionality"}, {"quote": "social login via Google"}]
    )
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.status == Status.CONFIRMED and not req.demoted
    assert [e.quote for e in req.evidence] == ["login functionality"]
    assert all(e.backend.verified for e in req.evidence)
    assert "1 quote(s)" in req.verification_warning


def test_unclear_with_failed_quote_is_flagged_not_demoted():
    item = llm_req(
        title="Deadline",
        status="UNCLEAR",
        evidence=[{"quote": "ASAP"}, {"quote": "by Friday"}],
        vague_term="ASAP",
        clarification_needed="Exact date?",
    )
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.status == Status.UNCLEAR and req.demoted is False
    assert [e.backend.verified for e in req.evidence] == [True, False]
    assert req.verification_warning
    assert req.vague_term == "ASAP"


def test_unclear_all_quotes_verified_has_no_warning():
    item = llm_req(
        title="Visual design", status="UNCLEAR", evidence=[{"quote": "modern"}],
        vague_term="modern", clarification_needed="Style and references?",
    )
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.verification_warning is None
    assert req.evidence[0].backend.start == 8


def test_hallucinated_vague_term_is_dropped():
    item = llm_req(
        title="Design", status="UNCLEAR", evidence=[{"quote": "modern"}],
        vague_term="minimalistic", clarification_needed="Style?",
    )
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.vague_term is None
    assert "vague term" in req.verification_warning


def test_vague_confirmed_candidate_requires_review():
    item = llm_req(title="Modern look", evidence=[{"quote": "modern"}], vague_term="modern")
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.status == Status.UNCLEAR and req.semantic_support.value == "weak"


def test_missing_item_gets_no_evidence_and_checklist_source():
    keys = frozenset({"pages", "deadline"})
    items = [
        llm_req(id="R1", title="Pages", status="MISSING", evidence=None, why_relevant="Scope", checklist_key="pages"),
        llm_req(id="R2", title="SEO", status="MISSING", evidence=None, why_relevant="Traffic", checklist_key=None),
        llm_req(id="R3", title="Odd", status="MISSING", evidence=None, why_relevant="x", checklist_key="not_a_key"),
    ]
    reqs = verify_requirements(SAMPLE_TEXT, items, known_checklist_keys=keys)
    assert all(r.evidence is None for r in reqs)
    assert [r.source for r in reqs] == [
        RequirementSource.CHECKLIST,
        RequirementSource.MODEL_SUGGESTED,
        RequirementSource.MODEL_SUGGESTED,
    ]


def test_missing_item_with_quote_from_llm_is_stripped_not_trusted():
    item = llm_req(
        title="Pages", status="MISSING", evidence=[{"quote": "admin dashboard"}], why_relevant="Scope"
    )
    assert item.evidence is None  # stripped at the LLM schema layer
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert req.evidence is None and req.status == Status.MISSING


def test_contradictory_requirement_retains_both_quotes_and_does_not_pick_a_side():
    text = "Simple one-page site with online store, three languages and an admin panel"
    item = llm_req(
        id="R1",
        title="Site complexity",
        status="UNCLEAR",
        evidence=[{"quote": "Simple one-page site"}, {"quote": "three languages and an admin panel"}],
        clarification_needed="Is it a simple one-page site, or a multilingual store with admin?",
        is_contradiction=True,
    )
    (req,) = verify_requirements(text, [item])
    assert req.status == Status.UNCLEAR and req.is_contradiction
    assert len(req.evidence) == 2 and all(e.backend.verified for e in req.evidence)

    brief = build_brief("ecommerce", [req])
    assert brief.confirmed_scope == []
    (line,) = brief.to_be_confirmed
    assert '"Simple one-page site"' in line and '"three languages and an admin panel"' in line


def test_duplicate_quotes_are_collapsed():
    item = llm_req(evidence=[{"quote": "modern"}, {"quote": " MODERN "}])
    (req,) = verify_requirements(SAMPLE_TEXT, [item])
    assert len(req.evidence) == 1


def test_evidence_offsets_account_for_emoji_in_request():
    text = "\U0001F600 Build a modern site"
    item = llm_req(evidence=[{"quote": "modern"}])
    (req,) = verify_requirements(text, [item])
    b = req.evidence[0].backend
    # emoji = UTF-16 units 0-1, so "modern" starts at unit 11 (code point 10).
    assert (b.start, b.end, b.matched_text, b.unit) == (11, 17, "modern", "utf16")
    assert text.index("modern") == 10


def test_llm_supplied_backend_objects_are_ignored():
    out = LLMOutput.model_validate(
        {
            "project_type": "website",
            "requirements": [
                {
                    "id": "R1", "title": "Site", "status": "CONFIRMED",
                    "evidence": [{"quote": "not in text", "backend": {"verified": True, "start": 0, "end": 3}}],
                }
            ],
        }
    )
    (req,) = verify_requirements(SAMPLE_TEXT, out.requirements)
    assert req.demoted is True
    assert req.evidence[0].backend.verified is False


@pytest.mark.parametrize("quote", ["", "   "])
def test_blank_quotes_rejected_by_llm_schema(quote):
    with pytest.raises(Exception):
        llm_req(evidence=[{"quote": quote}])
