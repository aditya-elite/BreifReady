"""Request, LLM-output and response schema validation + referential integrity."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.common import DISCLAIMER
from app.schemas.llm_output import LLMOutput, summarize_validation_error
from app.schemas.request import AnalyzeRequest
from app.schemas.response import (
    AnalyzeResponse,
    BackendEvidence,
    Brief,
    Deliverable,
    Evidence,
    Question,
    Requirement,
)

# ---------------------------------------------------------------- builders

OK_EV = Evidence(quote="login", backend=BackendEvidence(verified=True, start=0, end=5, matched_text="login"))
BAD_EV = Evidence(quote="nope", backend=BackendEvidence(verified=False))


def confirmed(rid="R1", title="Login"):
    return Requirement(id=rid, title=title, status="CONFIRMED", evidence=[OK_EV])


def unclear(rid="R2", title="Design"):
    return Requirement(
        id=rid, title=title, status="UNCLEAR", evidence=[OK_EV], clarification_needed="Which style?"
    )


def missing(rid="R3", title="Pages"):
    return Requirement(id=rid, title=title, status="MISSING", why_relevant="Scope", source="checklist")


def response(**overrides):
    reqs = overrides.pop("requirements", [confirmed(), unclear(), missing()])
    n_conf = sum(r.status == "CONFIRMED" for r in reqs)
    data = dict(
        project_type="website",
        requirements=reqs,
        questions=[Question(id="Q1", text="Which style?", priority="HIGH", requirement_ids=["R2"])],
        deliverables=[Deliverable(id="D1", item="Login module", requirement_id="R1", tag="confirmed")],
        brief=Brief(
            project_overview="x",
            confirmed_scope=[r.title for r in reqs if r.status == "CONFIRMED"],
            to_be_confirmed=["t"] * (len(reqs) - n_conf),
            disclaimer=DISCLAIMER,
        ),
    )
    data.update(overrides)
    return AnalyzeResponse(**data)


def test_valid_response_builds():
    assert response().schema_version == "1.1"


# ---------------------------------------------------------------- response: status/evidence rules


def test_missing_with_quote_is_rejected():
    with pytest.raises(ValidationError, match="MISSING items must not carry evidence"):
        Requirement(id="R3", title="Pages", status="MISSING", evidence=[OK_EV], why_relevant="x", source="checklist")


def test_missing_with_empty_evidence_list_is_rejected_too():
    with pytest.raises(ValidationError):
        Requirement(id="R3", title="Pages", status="MISSING", evidence=[], why_relevant="x", source="checklist")


def test_missing_requires_why_relevant_and_source():
    with pytest.raises(ValidationError):
        Requirement(id="R3", title="Pages", status="MISSING", source="checklist")
    with pytest.raises(ValidationError):
        Requirement(id="R3", title="Pages", status="MISSING", why_relevant="x")


def test_confirmed_requires_evidence():
    with pytest.raises(ValidationError, match="non-empty evidence"):
        Requirement(id="R1", title="Login", status="CONFIRMED", evidence=[])
    with pytest.raises(ValidationError, match="non-empty evidence"):
        Requirement(id="R1", title="Login", status="CONFIRMED", evidence=None)


def test_confirmed_with_unverified_quote_is_rejected():
    with pytest.raises(ValidationError, match="every quote to be verified"):
        Requirement(id="R1", title="Login", status="CONFIRMED", evidence=[OK_EV, BAD_EV])


def test_unclear_requires_evidence_and_clarification():
    with pytest.raises(ValidationError):
        Requirement(id="R2", title="x", status="UNCLEAR", evidence=None, clarification_needed="?")
    with pytest.raises(ValidationError, match="clarification_needed"):
        Requirement(id="R2", title="x", status="UNCLEAR", evidence=[OK_EV])


def test_unclear_with_unverified_quote_needs_warning():
    with pytest.raises(ValidationError, match="verification_warning"):
        Requirement(id="R2", title="x", status="UNCLEAR", evidence=[BAD_EV], clarification_needed="?")
    ok = Requirement(
        id="R2", title="x", status="UNCLEAR", evidence=[BAD_EV], clarification_needed="?",
        verification_warning="could not verify",
    )
    assert ok.evidence[0].backend.verified is False


def test_demoted_requires_warning_and_unverified_quotes():
    with pytest.raises(ValidationError):
        Requirement(id="R2", title="x", status="UNCLEAR", evidence=[OK_EV], clarification_needed="?", demoted=True,
                    verification_warning="w")
    with pytest.raises(ValidationError):
        Requirement(id="R2", title="x", status="UNCLEAR", evidence=[BAD_EV], clarification_needed="?", demoted=True)


def test_confirmed_cannot_be_demoted_or_contradiction():
    with pytest.raises(ValidationError):
        Requirement(id="R1", title="x", status="CONFIRMED", evidence=[OK_EV], demoted=True)
    with pytest.raises(ValidationError):
        Requirement(id="R1", title="x", status="CONFIRMED", evidence=[OK_EV], is_contradiction=True)


def test_invalid_enum_values_rejected():
    with pytest.raises(ValidationError):
        Requirement(id="R1", title="x", status="MAYBE", evidence=[OK_EV])
    with pytest.raises(ValidationError):
        Question(id="Q1", text="x", priority="URGENT", requirement_ids=["R1"])
    with pytest.raises(ValidationError):
        Deliverable(id="D1", item="x", tag="optional")


def test_requirement_id_format_enforced():
    with pytest.raises(ValidationError):
        Requirement(id="X1", title="x", status="CONFIRMED", evidence=[OK_EV])


def test_backend_evidence_consistency():
    with pytest.raises(ValidationError):
        BackendEvidence(verified=False, start=0, end=3, matched_text="abc")
    with pytest.raises(ValidationError):
        BackendEvidence(verified=True, start=0, matched_text="abc")  # end missing
    with pytest.raises(ValidationError):
        BackendEvidence(verified=True, start=5, end=5, matched_text="")
    with pytest.raises(ValidationError):
        BackendEvidence(verified=True, unit="utf8")


# ---------------------------------------------------------------- response: referential integrity


def test_dangling_requirement_id_in_question_is_rejected():
    q = Question(id="Q1", text="?", priority="LOW", requirement_ids=["R99"])
    with pytest.raises(ValidationError, match="unknown requirement ids"):
        response(questions=[q])


def test_dangling_requirement_id_in_deliverable_is_rejected():
    d = Deliverable(id="D1", item="x", requirement_id="R99", tag="suggested")
    with pytest.raises(ValidationError, match="unknown requirement id"):
        response(deliverables=[d])


def test_null_requirement_id_on_suggested_deliverable_is_allowed():
    d = Deliverable(id="D1", item="Hosting setup", requirement_id=None, tag="suggested")
    assert response(deliverables=[d]).deliverables[0].requirement_id is None


def test_confirmed_deliverable_must_link_to_a_confirmed_requirement():
    for bad in (
        Deliverable(id="D1", item="x", requirement_id=None, tag="confirmed"),
        Deliverable(id="D1", item="x", requirement_id="R2", tag="confirmed"),  # UNCLEAR
        Deliverable(id="D1", item="x", requirement_id="R3", tag="confirmed"),  # MISSING
    ):
        with pytest.raises(ValidationError, match="CONFIRMED requirement"):
            response(deliverables=[bad])


def test_duplicate_requirement_ids_rejected():
    with pytest.raises(ValidationError, match="duplicate requirement ids"):
        response(requirements=[confirmed("R1"), confirmed("R1", "Other"), missing()], questions=[])


def test_duplicate_question_ids_rejected():
    qs = [
        Question(id="Q1", text="a", priority="LOW", requirement_ids=["R2"]),
        Question(id="Q1", text="b", priority="LOW", requirement_ids=["R3"]),
    ]
    with pytest.raises(ValidationError, match="duplicate question ids"):
        response(questions=qs)


def test_duplicate_deliverable_ids_rejected():
    ds = [
        Deliverable(id="D1", item="a", requirement_id="R1", tag="confirmed"),
        Deliverable(id="D1", item="b", requirement_id="R1", tag="confirmed"),
    ]
    with pytest.raises(ValidationError, match="duplicate deliverable ids"):
        response(deliverables=ds)


def test_empty_requirements_need_a_notice():
    with pytest.raises(ValidationError, match="notice"):
        response(requirements=[], questions=[], deliverables=[])
    ok = response(requirements=[], questions=[], deliverables=[], notice="No project found.")
    assert ok.requirements == []


def test_brief_must_match_requirements():
    reqs = [confirmed(), unclear(), missing()]
    bad = Brief(project_overview="x", confirmed_scope=["a", "b"], to_be_confirmed=["c"], disclaimer=DISCLAIMER)
    with pytest.raises(ValidationError, match="confirmed_scope"):
        response(requirements=reqs, brief=bad)
    bad = Brief(project_overview="x", confirmed_scope=["Login"], to_be_confirmed=["c"], disclaimer=DISCLAIMER)
    with pytest.raises(ValidationError, match="to_be_confirmed"):
        response(requirements=reqs, brief=bad)
    bad = Brief(project_overview="x", confirmed_scope=["Login"], to_be_confirmed=["c", "d"], disclaimer="mine")
    with pytest.raises(ValidationError, match="disclaimer"):
        response(requirements=reqs, brief=bad)


def test_response_forbids_unknown_fields():
    with pytest.raises(ValidationError):
        Requirement(id="R1", title="x", status="CONFIRMED", evidence=[OK_EV], confidence=0.97)


# ---------------------------------------------------------------- LLM output schema


def _llm(**kw):
    data = {
        "project_type": "website",
        "requirements": [{"id": "R1", "title": "Site", "status": "CONFIRMED", "evidence": [{"quote": "site"}]}],
    }
    data.update(kw)
    return data


def test_llm_output_minimal_valid():
    out = LLMOutput.model_validate(_llm())
    assert out.questions == [] and out.prompt_injection_detected is False


def test_llm_missing_with_quote_is_stripped():
    data = _llm(
        requirements=[
            {"id": "R1", "title": "Pages", "status": "MISSING", "why_relevant": "x", "evidence": [{"quote": "q"}]}
        ]
    )
    assert LLMOutput.model_validate(data).requirements[0].evidence is None


def test_llm_confirmed_or_unclear_without_evidence_rejected():
    for status in ("CONFIRMED", "UNCLEAR"):
        data = _llm(requirements=[{"id": "R1", "title": "x", "status": status, "clarification_needed": "?"}])
        with pytest.raises(ValidationError, match="evidence"):
            LLMOutput.model_validate(data)


def test_llm_missing_requires_why_relevant():
    with pytest.raises(ValidationError, match="why_relevant"):
        LLMOutput.model_validate(_llm(requirements=[{"id": "R1", "title": "x", "status": "MISSING"}]))


def test_llm_contradiction_needs_two_quotes_and_unclear_status():
    base = {"id": "R1", "title": "x", "status": "UNCLEAR", "clarification_needed": "?", "is_contradiction": True,
            "evidence": [{"quote": "a"}]}
    with pytest.raises(ValidationError, match="both conflicting quotes"):
        LLMOutput.model_validate(_llm(requirements=[base]))
    bad = {**base, "status": "CONFIRMED", "evidence": [{"quote": "a"}, {"quote": "b"}]}
    with pytest.raises(ValidationError, match="only UNCLEAR"):
        LLMOutput.model_validate(_llm(requirements=[bad]))


def test_llm_duplicate_and_dangling_ids_rejected():
    r = {"id": "R1", "title": "x", "status": "CONFIRMED", "evidence": [{"quote": "a"}]}
    with pytest.raises(ValidationError, match="duplicate requirement ids"):
        LLMOutput.model_validate(_llm(requirements=[r, r]))
    q = {"id": "Q1", "text": "?", "priority": "HIGH", "requirement_ids": ["R7"]}
    with pytest.raises(ValidationError, match="unknown requirement ids"):
        LLMOutput.model_validate(_llm(questions=[q]))
    d = {"item": "x", "requirement_id": "R7", "tag": "suggested"}
    with pytest.raises(ValidationError, match="unknown requirement id"):
        LLMOutput.model_validate(_llm(deliverables=[d]))
    qq = {"id": "Q1", "text": "?", "priority": "HIGH", "requirement_ids": ["R1"]}
    with pytest.raises(ValidationError, match="duplicate question ids"):
        LLMOutput.model_validate(_llm(questions=[qq, qq]))


def test_llm_non_project_text_requires_notice():
    with pytest.raises(ValidationError, match="notice"):
        LLMOutput.model_validate(_llm(requirements=[]))
    out = LLMOutput.model_validate(_llm(requirements=[], notice="This is not a project request."))
    assert out.requirements == []


def test_llm_bad_enums_rejected():
    with pytest.raises(ValidationError):
        LLMOutput.model_validate(_llm(project_type="spaceship"))
    r = {"id": "R1", "title": "x", "status": "SORTA", "evidence": [{"quote": "a"}]}
    with pytest.raises(ValidationError):
        LLMOutput.model_validate(_llm(requirements=[r]))


def test_llm_extra_fields_are_ignored_not_trusted():
    out = LLMOutput.model_validate(_llm(confidence=0.99, brief="LLM written brief"))
    assert not hasattr(out, "brief") and not hasattr(out, "confidence")


def test_validation_summary_contains_locations_but_not_input_values():
    secret = "SECRET-CLIENT-TEXT"
    try:
        LLMOutput.model_validate(_llm(project_type=secret))
    except ValidationError as exc:
        summary = summarize_validation_error(exc)
        assert "project_type" in summary
        assert secret not in summary
    else:  # pragma: no cover
        pytest.fail("expected a validation error")


# ---------------------------------------------------------------- request schema


def test_request_text_is_returned_untouched():
    text = "  Build a site\r\nwith login\t \n"
    assert AnalyzeRequest(text=text).text == text  # no strip, no newline normalisation


@pytest.mark.parametrize("bad", ["", "   ", "\n\n\t \r\n", "short"])
def test_request_rejects_empty_whitespace_and_too_short(bad):
    with pytest.raises(ValidationError):
        AnalyzeRequest(text=bad)


def test_request_length_limits_use_settings(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("MAX_CHARS", "50")
    get_settings.cache_clear()
    AnalyzeRequest(text="x" * 50)
    with pytest.raises(ValidationError, match="too long"):
        AnalyzeRequest(text="x" * 51)


def test_whitespace_padding_cannot_satisfy_minimum():
    with pytest.raises(ValidationError, match="too short"):
        AnalyzeRequest(text="ab" + " " * 50)


@pytest.mark.parametrize("code", [0x00, 0x01, 0x08, 0x0B, 0x0C, 0x0E, 0x1F, 0x7F])
def test_request_rejects_disallowed_control_characters(code):
    with pytest.raises(ValidationError, match="control characters"):
        AnalyzeRequest(text=f"Build a website{chr(code)}please")


@pytest.mark.parametrize("ch", ["\n", "\r", "\t", "\r\n"])
def test_request_allows_newlines_and_tabs(ch):
    assert AnalyzeRequest(text=f"Build a website{ch}please").text.endswith("please")


@pytest.mark.parametrize("sur", ["\ud800", "\udfff", "\ud83d"])
def test_request_rejects_unpaired_surrogates(sur):
    with pytest.raises(ValidationError):
        AnalyzeRequest(text=f"Build a website {sur} please")


def test_request_accepts_valid_astral_characters():
    assert AnalyzeRequest(text="Build a site \U0001F600 please").text.count("\U0001F600") == 1


def test_request_project_type_override_validated():
    assert AnalyzeRequest(text="Build a website please", project_type_override="ecommerce").project_type_override == "ecommerce"
    assert AnalyzeRequest(text="Build a website please", project_type_override=None).project_type_override is None
    with pytest.raises(ValidationError):
        AnalyzeRequest(text="Build a website please", project_type_override="spaceship")


def test_request_forbids_extra_fields():
    with pytest.raises(ValidationError):
        AnalyzeRequest(text="Build a website please", admin=True)

def test_confirmed_brief_text_cannot_be_substituted():
    reqs=[confirmed(),unclear(),missing()]
    bad=Brief(project_overview="x",confirmed_scope=["Unrequested payments"],to_be_confirmed=["a","b"],disclaimer=DISCLAIMER)
    with pytest.raises(ValidationError,match="confirmed_scope"):
        response(requirements=reqs,brief=bad)
