"""Local mode: separate requirements from compound sentences, and stated items are not reported missing."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.verifier import to_utf16

ORIGINAL = "Build a website for a bakery with login and online payment. Budget INR 50000. Delivery by 25 January 2027."


@pytest.fixture
def client():
    return TestClient(create_app(Settings(rate_limit_per_minute=1000, rate_limit_per_day=10000)))


def analyse(client, text):
    body = client.post("/analyze/local", json={"text": text}).json()
    stated = [r for r in body["requirements"] if r["status"] != "MISSING"]
    missing = {r["title"] for r in body["requirements"] if r["status"] == "MISSING"}
    return body, stated, missing


def test_compound_request_gives_one_requirement_per_item(client):
    body, stated, missing = analyse(client, ORIGINAL)
    assert [(r["title"], r["status"]) for r in stated] == [
        ("Build a website for a bakery", "CONFIRMED"), ("login", "CONFIRMED"), ("online payment", "CONFIRMED"),
        ("Budget INR 50000", "CONFIRMED"), ("Delivery by 25 January 2027", "CONFIRMED"),
    ]
    assert not missing & {"Budget", "Delivery date"}
    assert body["project_type"] == "website"  # payment alone does not make it e-commerce
    for requirement in stated:
        evidence = requirement["evidence"][0]
        start = ORIGINAL.index(evidence["quote"])
        assert evidence["backend"]["verified"]
        assert to_utf16(ORIGINAL, start, start + len(evidence["quote"])) == (evidence["backend"]["start"], evidence["backend"]["end"])


@pytest.mark.parametrize("date", ["25/01/2027", "January 25, 2027", "2027-01-25", "25 Jan 2027"])
def test_date_formats_are_not_reported_missing(client, date):
    _, stated, missing = analyse(client, f"We need a website. Delivery by {date}.")
    assert any(date in r["title"] and r["status"] == "CONFIRMED" for r in stated)
    assert "Delivery date" not in missing


@pytest.mark.parametrize("sentence", ["Delivery by 31 February 2027.", "Maybe deliver by 10 March 2027."])
def test_invalid_or_tentative_dates_need_review(client, sentence):
    _, stated, missing = analyse(client, f"We need a website. {sentence}")
    assert stated[-1]["status"] == "UNCLEAR" and "Delivery date" not in missing


@pytest.mark.parametrize("sentence", [
    "Add login but no payment.", "We need login or signup.", "We need a website with login if the budget allows.",
    "Add login and payment without any admin panel.",
])
def test_negated_conditional_or_choice_sentences_are_not_split(client, sentence):
    _, stated, _ = analyse(client, sentence)
    assert [r["title"] for r in stated] == [sentence.rstrip(".")]
    assert stated[0]["status"] == "UNCLEAR"


def test_separate_subjects_around_but_are_separate_requirements(client):
    _, stated, _ = analyse(client, "No admin approval is required, but we need an admin dashboard.")
    assert [(r["title"], r["status"]) for r in stated] == [
        ("No admin approval is required", "UNCLEAR"), ("we need an admin dashboard", "CONFIRMED")]


def test_currency_abbreviation_does_not_break_the_sentence(client):
    body, stated, missing = analyse(client, "Budget is Rs. 50,000 for the website.")
    assert [r["title"] for r in stated] == ["Budget is Rs. 50,000 for the website"]
    assert "Budget" not in missing and not body.get("local_omissions")


def test_admin_approval_is_not_read_as_the_admin_dashboard(client):
    body = client.post("/changes/reconcile", json={
        "text": "No admin approval is required.", "mode": "rules",
        "requirements": [{"key": "R1", "title": "Admin dashboard", "status": "CONFIRMED", "quotes": ["Admin dashboard"]}],
    }).json()
    assert all(p["target_key"] is None for p in body["proposals"])
