"""Round 2 behaviours: semantic support, occurrences, ambiguity, contradictions, relevance, dedupe, brief."""
from __future__ import annotations

import pytest

from app.config import Settings
from app.schemas.common import ProjectType, SemanticSupport, Status, VerificationStatus
from app.schemas.request import AnalyzeRequest
from app.services.ambiguity import classify
from app.services.checklists import applicable_items
from app.services.contradictions import detect_conflicts
from app.services.pipeline import run_pipeline
from app.services.semantics import check_semantic_support
from app.services.verifier import locate, verify_requirements
from tests.conftest import llm_req
from tests.fakes import FakeLLM


def run(text, reqs, **kw):
    ans = {"project_type": kw.get("project_type", "website"), "prompt_injection_detected": False,
           "notice": None, "requirements": reqs, "questions": [], "deliverables": []}
    return pytest.importorskip("asyncio").run(
        run_pipeline(AnalyzeRequest(text=text), FakeLLM(ans), Settings())
    )


def conf(i, title, quote, **kw):
    return {"id": f"R{i}", "title": title, "status": "CONFIRMED", "evidence": [{"quote": quote}], **kw}


# ------------------------------------------------------------------ semantic support
@pytest.mark.parametrize(
    "title,quote,expected",
    [
        ("E-commerce website", "Build a modern e-commerce website", SemanticSupport.SUPPORTED),
        ("Login functionality", "login functionality", SemanticSupport.SUPPORTED),
        ("Stripe payments", "payment integration", SemanticSupport.WEAK),
        ("Five pages", "one-page website", SemanticSupport.WEAK),
        ("Admin dashboard", "login functionality", SemanticSupport.WEAK),
    ],
)
def test_semantic_support(title, quote, expected):
    assert check_semantic_support(title, None, [quote]) == expected


def test_weak_semantic_support_downgrades_to_unclear_with_warning():
    text = "We need payment integration."
    (req,) = verify_requirements(text, [llm_req(title="Stripe payments", evidence=[{"quote": "payment integration"}])])
    assert req.status == Status.UNCLEAR
    assert req.semantic_support == SemanticSupport.WEAK
    assert req.verification_status == VerificationStatus.NEEDS_REVIEW
    assert "human review" in req.verification_warning
    assert req.evidence  # the quote is kept


def test_supported_confirmed_is_verified():
    (req,) = verify_requirements("Add login functionality.", [llm_req(title="Login", evidence=[{"quote": "login functionality"}])])
    assert req.status == Status.CONFIRMED and req.verification_status == VerificationStatus.VERIFIED


# ------------------------------------------------------------------ occurrences / unicode
def test_repeated_quote_returns_every_occurrence():
    text = "Add login. Later we also want login for admins."
    m = locate(text, "login")
    assert m.multiple_matches and len(m.occurrences) == 2
    for s, e, t in m.occurrences:
        assert text[s:e] == t


def test_occurrence_offsets_are_utf16_after_emoji_and_tamil():
    text = "😀 வணக்கம் we need login. 😀 login again"
    m = locate(text, "login")
    raw = text.encode("utf-16-le")
    assert len(m.occurrences) == 2
    for s, e, t in m.occurrences:
        assert raw[s * 2 : e * 2].decode("utf-16-le") == t


# ------------------------------------------------------------------ ambiguity
def test_modern_in_ecommerce_asks_about_visual_style_for_the_store():
    a = classify("modern", "Build a modern e-commerce website", ProjectType.ECOMMERCE)
    assert a.category == "visual_design" and "online store" in a.question and "reference stores" in a.question


def test_asap_is_a_timeline_question_not_a_style_question():
    a = classify("ASAP", "Complete it ASAP", ProjectType.WEBSITE)
    assert a.category == "timeline" and "delivery date" in a.question


def test_fast_means_latency_for_api_and_delivery_in_context():
    assert classify("fast", "needs to be fast", ProjectType.API_BACKEND).category == "performance"
    assert "response time" in classify("fast", "needs to be fast", ProjectType.API_BACKEND).question
    assert classify("fast", "Please complete it fast", ProjectType.WEBSITE).category == "timeline"


def test_unknown_vague_term_has_no_rule():
    assert classify("zesty", "make it zesty", ProjectType.WEBSITE) is None


def test_pipeline_sets_ambiguity_category_and_dedupes_schedule_question():
    text = "Build a modern e-commerce website. Complete it ASAP."
    resp = run(text, [
        conf(1, "E-commerce website", "Build a modern e-commerce website"),
        {"id": "R2", "title": "Visual design", "status": "UNCLEAR", "evidence": [{"quote": "modern"}],
         "vague_term": "modern", "clarification_needed": "style", "checklist_key": "design_references"},
        {"id": "R3", "title": "Deadline", "status": "UNCLEAR", "evidence": [{"quote": "ASAP"}],
         "vague_term": "ASAP", "clarification_needed": "date", "checklist_key": "deadline"},
    ], project_type="ecommerce")
    cats = {r.id: r.ambiguity_category for r in resp.requirements}
    assert cats["R2"] == "visual_design" and cats["R3"] == "timeline"
    schedule = [q for q in resp.questions if "delivery date" in q.text]
    assert len(schedule) == 1 and len(schedule[0].requirement_ids) >= 2  # deadline + milestones merged
    texts = [q.text.lower() for q in resp.questions]
    assert len(texts) == len(set(texts))
    assert all(q.topic for q in resp.questions)


# ------------------------------------------------------------------ contradictions
def test_one_page_with_five_pages_is_detected_with_both_quotes():
    text = "Build a one-page website with five separate pages."
    (c,) = detect_conflicts(text)
    assert c.key == "pages" and all(q in text for q in c.quotes)


@pytest.mark.parametrize("text", ["One-page site with a contact form.", "A five page website.", "Build a site."])
def test_no_false_positive_conflicts(text):
    assert detect_conflicts(text) == []


def test_pipeline_preserves_both_statements_even_if_model_misses_the_conflict():
    text = "Build a one-page website with five separate pages."
    resp = run(text, [conf(1, "One-page website", "Build a one-page website"), conf(2, "Five pages", "five separate pages")])
    c = [r for r in resp.requirements if r.is_contradiction]
    assert len(c) == 1 and c[0].status == Status.UNCLEAR
    assert {e.quote for e in c[0].evidence} == {"one-page", "five separate pages"}
    assert not [r for r in resp.requirements if r.status == Status.CONFIRMED]  # no side was chosen
    assert resp.brief.confirmed_scope == []
    assert len(resp.brief.conflicts) == 1 and "one-page" in resp.brief.conflicts[0]
    assert any("one-page" in q.text and q.priority.value == "HIGH" for q in resp.questions)
    assert not any(r.status == Status.MISSING and r.title == "Number of pages" for r in resp.requirements)


# ------------------------------------------------------------------ relevance
def test_checklist_is_selected_by_context_not_blindly():
    plain = {i.key for i in applicable_items(ProjectType.WEBSITE, "Build a portfolio website.")}
    shop = {i.key for i in applicable_items(ProjectType.WEBSITE, "Build a website with checkout and payment.")}
    assert shop > plain


def test_named_gateway_settles_the_payment_decision_but_vague_mention_does_not():
    base = [conf(1, "Payment integration", "payment integration", checklist_key="payments")]
    vague = run("Build a store with payment integration.", base, project_type="ecommerce")
    assert any("payment methods" in r.title.lower() and r.status == Status.MISSING for r in vague.requirements)
    named = run("Build a store with Stripe payments.", [conf(1, "Stripe payments", "Stripe payments", checklist_key="payments")], project_type="ecommerce")
    assert not any("payment methods" in r.title.lower() and r.status == Status.MISSING for r in named.requirements)


def test_api_backend_project_gets_api_specific_gaps():
    resp = run("Build a REST API for our orders.", [conf(1, "REST API", "Build a REST API")], project_type="api_backend")
    titles = " ".join(r.title.lower() for r in resp.requirements if r.status == Status.MISSING)
    assert "endpoint" in titles and "documentation" in titles
    assert "page" not in titles


# ------------------------------------------------------------------ brief
def test_only_confirmed_items_become_scope_and_editing_is_not_in_backend_state():
    text = "Build a modern e-commerce website with login functionality. Complete it ASAP."
    resp = run(text, [conf(1, "E-commerce website", "Build a modern e-commerce website"),
                      conf(2, "Login functionality", "login functionality"),
                      {"id": "R3", "title": "Deadline", "status": "UNCLEAR", "evidence": [{"quote": "ASAP"}],
                       "vague_term": "ASAP", "clarification_needed": "date"}], project_type="ecommerce")
    assert resp.brief.confirmed_scope == ["E-commerce website", "Login functionality"]
    assert all(r.title not in resp.brief.confirmed_scope for r in resp.requirements if r.status != Status.CONFIRMED)
    assert any("ASAP" in line for line in resp.brief.to_be_confirmed)
