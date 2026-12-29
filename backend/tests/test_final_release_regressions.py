"""Targeted release regressions; synthetic fixtures, not model accuracy measurements."""
import pytest
from app.schemas.llm_output import LLMRequirement
from app.schemas.workspace import RegisterItem
from app.services.reconcile import reconcile
from app.services.verifier import verify_requirements


def verify(text, title, quote):
    return verify_requirements(text, [LLMRequirement(
        id="R1", title=title, status="CONFIRMED", evidence=[{"quote": quote}]
    )])[0]


@pytest.mark.parametrize("title", ["Make online payments", "Making online payments", "Make online payment"])
def test_payment_light_verb_does_not_cost_stated_requirement(title):
    result = verify("Build a website with online payment.", title, "online payment")
    assert result.status == "CONFIRMED"
    assert result.evidence[0].quote == "online payment"


@pytest.mark.parametrize("text,title,quote", [
    ("Build a website with payment.", "Make online payments", "payment"),
    ("Build a website with online payment.", "Make online payments using Stripe", "online payment"),
    ("Build a website with online payment.", "Admin can make online payments", "online payment"),
    ("Build a website without online payment.", "Make online payments", "online payment"),
    ("Maybe add online payment.", "Make online payments", "online payment"),
    ("Build a website with online payment.", "Make recurring online payments", "online payment"),
    ("A doctor can make online payments.", "Patients can make online payments", "make online payments"),
])
def test_payment_mapping_keeps_guardrails(text, title, quote):
    assert verify(text, title, quote).status == "UNCLEAR"


PAYMENT = [RegisterItem(key="R1", title="Online fee payment", status="CONFIRMED", quotes=["Online fee payment"])]


@pytest.mark.parametrize("message", [
    "Members pay their fees only in cash at the desk",
    "Fees counter pe hi denge",
    "फीस नकद ही लेंगे",
    "fees counter la mattum",
    "Members pay only by COD",
    "Fees sirf cash mein lenge, online kuch nahi",
])
def test_exclusive_offline_payment_is_reported_as_conflict(message):
    (proposal,) = reconcile(PAYMENT, message)
    assert (proposal["type"], proposal["target_key"], proposal["confidence"]) == ("contradiction", "R1", "clear")
    assert message[proposal["start"]:proposal["end"]] == proposal["instruction"]


@pytest.mark.parametrize("message", [
    "Members can also pay in cash at the desk",
    "Fees can be paid when you arrive",
    "Fees are not due until arrival",
    "Fees can be paid in cash or online",
])
def test_optional_or_delayed_payment_is_not_an_exclusion(message):
    assert all(p["type"] != "contradiction" for p in reconcile(PAYMENT, message))

def test_explicit_offline_replacement_remains_a_removal():
    (proposal,) = reconcile(PAYMENT, "Remove online payment and accept cash only")
    assert proposal["type"] == "removal"


ADMIN = [RegisterItem(key="R1", title="Admin login for 2 users", status="CONFIRMED", quotes=["Admin login for 2 users"])]


@pytest.mark.parametrize("message", [
    "Five staff need the admin login.",
    "Admin login 4 per ku venum.",
    "Admin login for 3 people.",
])
def test_count_of_same_admin_access_group_is_compared(message):
    (p,) = reconcile(ADMIN, message)
    assert (p["type"], p["target_key"]) == ("contradiction", "R1")


@pytest.mark.parametrize("message", [
    "Admin login for 2 people.",
    "Admin login 2 per ku venum.",
    "We have 5 staff in the office.",
])
def test_equal_count_or_unrelated_staff_does_not_conflict(message):
    assert all(p["type"] != "contradiction" for p in reconcile(ADMIN,message))


def test_explicit_admin_count_modification_stays_modification():
    (p,) = reconcile(ADMIN, "Change admin login to 4 users.")
    assert p["type"] == "modification"


def test_tanglish_exclusive_payment_statement_is_conflict_not_command():
    (p,) = reconcile(PAYMENT, "Fees cash la dhaan vaanguvom, online venda.")
    assert (p["type"], p["target_key"]) == ("contradiction", "R1")
    (p,) = reconcile(PAYMENT, "Payment integration venda.")
    assert p["type"] == "removal"
