"""Regression cases from the independent review of the preceding archive."""
import pytest
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements
from app.services.contradictions import detect_conflicts
from app.services.pipeline import run_pipeline
from app.llm.base import LLMClient
from app.config import Settings
from app.schemas.request import AnalyzeRequest

CASES=[
("Build a website for a clinic.","Build a website for a school.",False),
("Only staff can approve refunds.","Customers can approve refunds.",False),
("Admin can read reports.","Admin can delete reports.",False),
("The website should display prices in euros.","The website should display prices in dollars.",False),
("Our current website has login, but the new website does not need it.","Login functionality",False,"Our current website has login"),
("A mobile app is planned for phase 4.","Mobile app",False),
("We need 10GB storage.","We need 100GB storage.",False),
("Maximum upload size is 5 MB.","Maximum upload size is 50 MB.",False),
("The dashboard must support sales reports.","Dashboard",True),
("Allow guests to browse; staff must sign in.","Staff sign in",True,"staff must sign in"),
("We require a dashboard without export functionality.","Dashboard",True),
("We do not need a payment gateway.","Payment gateway",False),
("Deadline is 2027-02-01.","Deadline is 2027-03-01.",False),
("Budget is USD 500. Budget is INR 500.","Budget is USD 500.",True,"Budget is USD 500."),
("Use an API for weather data.","Use an API for banking data.",False),
("Customers can view orders.","Customers can edit orders.",False),
("Payment integration is mandatory if approved by management.","Payment integration",False),
("The app should have two pages.","The app should have three pages.",False),
("Website must support Tamil and English.","Website must support Tamil and Hindi.",False),
("Limit maximum latency to 1 second.","Limit maximum latency to 1000 milliseconds.",True),
]
@pytest.mark.parametrize("case",CASES)
def test_review_regression(case):
    source,claim,expected,*quote=case
    r=verify_requirements(source,[LLMRequirement(id="R1",title=claim,status="CONFIRMED",evidence=[{"quote":quote[0] if quote else source}])])[0]
    assert (r.status=="CONFIRMED")==expected

class Scripted(LLMClient):
    def __init__(self,data):self.data=data
    async def analyze(self,*args):return self.data

async def analyze(source,claim,quote,deliverable=None):
    raw={"project_type":"website","requirements":[{"id":"R1","title":claim,"status":"CONFIRMED","evidence":[{"quote":quote}]}],"questions":[],"deliverables":[{"item":deliverable,"requirement_id":"R1","tag":"confirmed"}] if deliverable else []}
    return await run_pipeline(AnalyzeRequest(text=source),Scripted(raw),Settings())

@pytest.mark.asyncio
async def test_language_cannot_enter_final_scope_or_deliverable():
    s="Website must support Tamil and English."
    r=await analyze(s,"Website must support Tamil and Hindi.",s)
    assert not r.brief.confirmed_scope
    r=await analyze(s,s,s,"Website must support Tamil and Hindi.")
    assert not any(d.tag=="confirmed" for d in r.deliverables)

@pytest.mark.asyncio
async def test_currency_conflict_blocks_scope():
    r=await analyze("Budget is USD 500. Budget is INR 500.","Budget is USD 500.","Budget is USD 500.")
    assert not r.brief.confirmed_scope and r.brief.conflicts

@pytest.mark.asyncio
async def test_distinct_platforms_are_not_conflict():
    assert not detect_conflicts("Android only for guests. iOS only for administrators.")

@pytest.mark.asyncio
async def test_historical_and_future_not_current_scope():
    for s,t,q in [("A mobile app is planned for phase 4.","Mobile app","A mobile app is planned for phase 4."),("Our current website has login, but the new website does not need it.","Login functionality","Our current website has login")]:
        r=await analyze(s,t,q)
        assert not r.brief.confirmed_scope

@pytest.mark.asyncio
async def test_deliverable_numeric_mismatch():
    s="Budget is USD 500."
    r=await analyze(s,s,s,"Budget is INR 500.")
    assert not any(d.tag=="confirmed" for d in r.deliverables)

@pytest.mark.parametrize("source,claim,expected",[
("Budget cannot exceed INR 10000.","Budget is INR 10000.",False),
("Visitors can browse products, employees can manage products.","Visitors can manage products.",False),
("Use Stripe or PayPal pending confirmation.","Stripe",False),
("Upload size must be at most 10 MB.","Upload size must be at most 10000000 bytes.",True),
("Storage capacity is 2 GiB.","Storage capacity is 2 GB.",False),
("Customers can view orders and admins can delete orders.","Customers can delete orders.",False),
("Budget is between ₹10000 and ₹20000.","Budget is ₹20000.",False),
])
def test_additional_probe_regressions(source,claim,expected):
    r=verify_requirements(source,[LLMRequirement(id="R1",title=claim,status="CONFIRMED",evidence=[{"quote":source}])])[0]
    assert (r.status=="CONFIRMED")==expected

def test_verification_trace_distinguishes_skipped_checks():
    from app.schemas.llm_output import LLMRequirement
    from app.services.verifier import verify_requirements
    raw=LLMRequirement(id="R1",title="Budget is USD 500",status="CONFIRMED",evidence=[{"quote":"Budget is INR 500."}])
    r=verify_requirements("Budget is INR 500.",[raw])[0]
    assert [x.result for x in r.verification_checks]==["passed","failed","skipped"]
    assert r.status=="UNCLEAR"
