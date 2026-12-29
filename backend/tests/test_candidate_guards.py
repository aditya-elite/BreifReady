import pytest
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements
from app.services.constraints import extract_constraints, incompatible
from app.services.contradictions import detect_conflicts
from app.services.intelligence import build_intelligence
from app.services.nli import review

def verify(source, claim, quote=None):
    raw=LLMRequirement(id="R1",title=claim,status="CONFIRMED",evidence=[{"quote":quote or source}])
    return verify_requirements(source,[raw])[0]

@pytest.mark.parametrize("source,claim,quote,expected",[
("Budget is $5,000.","Budget is ₹5,000.",None,"UNCLEAR"),
("Build a website, not a mobile app.","Website","Build a website","CONFIRMED"),
("Build a website, not a mobile app.","Mobile app","not a mobile app","UNCLEAR"),
("The mobile application will be evaluated after the website.","Mobile application",None,"UNCLEAR"),
("Use Stripe only if the client approves.","Stripe",None,"UNCLEAR"),
("Budget must be below ₹10,000.","Budget is ₹10,000.",None,"UNCLEAR"),
("API response time must remain below 200 milliseconds.","API response time must remain below 200 seconds.",None,"UNCLEAR"),
("Build a website.","Build a website with admin dashboard and online payments.",None,"UNCLEAR"),
("We need login for admins only.","Login functionality",None,"UNCLEAR"),
("Budget must not exceed ₹25000.","Budget must not exceed ₹25000.",None,"CONFIRMED"),
("Build a website.","Website",None,"CONFIRMED"),
("Budget is EUR 500.","Budget is USD 500.",None,"UNCLEAR"),
])
def test_candidate(source,claim,quote,expected):
    assert verify(source,claim,quote).status==expected

@pytest.mark.parametrize("source,expected",[
("No login is required for guests, but admin login is mandatory.",False),
("No login required. Users must have login.",True),
("Budget must be below ₹10000. Budget must be at least ₹15000.",True),
("API response time must be below 200 milliseconds. API response time must be at least 1 second.",True),
("Budget must be below ₹10000. Budget must be at least ₹5000.",False),
])
def test_conflicts(source,expected):
    assert bool(detect_conflicts(source))==expected

def test_decimal_conversion():
    a=extract_constraints("Response time below 0.2 seconds")[0]
    b=extract_constraints("Response time above 200 milliseconds")[0]
    assert a.canonical_value==b.canonical_value
    assert incompatible(a,b)

def test_report_offsets_graph():
    source="🚀 Budget must not exceed ₹25000."
    r=verify(source,"Budget must not exceed ₹25000.","Budget must not exceed ₹25000.")
    report=build_intelligence([r],[],[])
    c=report.constraints[0]
    assert source.encode("utf-16-le")[c.evidence_start*2:c.evidence_end*2].decode("utf-16-le")==c.quote
    assert c.upper_bound=="25000" and c.lower_bound is None
    assert report.nodes[0].id=="R1"

def test_nli_never_promotes_and_demotes():
    r=verify("Build a website.","Website")
    changed,mode=review([r],classifier=lambda *_:"contradiction")
    assert changed[0].status=="UNCLEAR"
    assert mode.startswith("local_nli")
    changed,_=review(changed,classifier=lambda *_:"entailment")
    assert changed[0].status=="UNCLEAR"

def test_nli_missing_path():
    r=verify("Build a website.","Website")
    changed,mode=review([r],path="/nonexistent/local/model")
    assert changed==[r]
    assert "unavailable" in mode
