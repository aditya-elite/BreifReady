"""Independent safety regression probes; no external provider or credits."""
import pytest
from app.schemas.common import Status, ProjectType
from app.schemas.llm_output import LLMRequirement, LLMDeliverable
from app.services.verifier import verify_requirements
from app.services.contradictions import detect_conflicts
from app.services.brief_builder import build_deliverables, build_brief
from app.services.checklists import applicable_items

def candidate(source, title, quote, description=None):
    return verify_requirements(source, [LLMRequirement(id="R1", title=title, description=description, status="CONFIRMED", evidence=[{"quote":quote}])])[0]

@pytest.mark.parametrize("source,title,quote,description", [
    ("No login is needed.", "Login functionality", "login", None),
    ("Build a website.", "Website with admin dashboard", "Build a website", None),
    ("Need payment integration.", "Payment integration", "payment integration", "Cryptocurrency payments"),
    ("Use Stripe payments only if approved.", "Stripe payments", "Stripe payments", None),
    ("Mobile app might be needed later.", "Mobile app", "Mobile app", None),
    ("Budget is less than 10000 INR.", "Budget 10000 INR", "10000 INR", None),
    ("Build a fast website.", "Fast website", "fast website", None),
    ("Exclude registration and login.", "Registration", "registration", None),
    ("No login or registration.", "Registration", "registration", None),
    ("Payment gateway not required.", "Payment gateway", "Payment gateway", None),
])
def test_no_unsupported_confirmations(source,title,quote,description):
    req=candidate(source,title,quote,description)
    assert req.status == Status.UNCLEAR
    assert not build_brief(ProjectType.WEBSITE,[req]).confirmed_scope

def test_simple_positive_stays_confirmed():
    assert candidate("Build a website.","Website development","Build a website").status == Status.CONFIRMED

def test_unrelated_deliverable_rejected():
    req=candidate("Build a website.","Website","website")
    d=build_deliverables([req],[LLMDeliverable(item="Admin dashboard",requirement_id="R1",tag="confirmed")])
    assert d[0].tag == "suggested"

@pytest.mark.parametrize("source", [
    "No login or registration is required.",
    "Android only, iOS is explicitly out of scope.",
    "One-page website at launch, five pages in phase two.",
    "Budget is ₹5000. Updated budget is ₹15000.",
])
def test_not_a_conflict(source):
    assert detect_conflicts(source)==[]

@pytest.mark.parametrize("source,key",[
    ("Budget is ₹5000. Budget is ₹15000.","budget"),
    ("Deadline is 2026-12-22. Deadline is 2026-12-24.","deadline"),
    ("No login required. Users must have login.","login"),
    ("One-page website with five pages.","pages"),
])
def test_actual_conflicts(source,key):
    assert key in {c.key for c in detect_conflicts(source)}

def test_excluded_payment_trigger():
    keys={i.key for i in applicable_items(ProjectType.WEBSITE, "Build a website with no payment or checkout.")}
    assert "payments" not in keys
