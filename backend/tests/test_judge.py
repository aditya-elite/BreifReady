import pytest
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements

def verify(source, title="Dashboard", quote="dashboard"):
    return verify_requirements(source,[LLMRequirement(id="R1",title=title,status="CONFIRMED",evidence=[{"quote":quote}])])[0]

@pytest.mark.parametrize("hedge",["maybe","perhaps","if possible","ideally","could","might","nice to have","not sure","we are thinking"])
@pytest.mark.parametrize("same",[True,False])
def test_hedges(hedge,same):
    text=f"{hedge} add a dashboard" if same else f"{hedge} add a blog, but the dashboard is required"
    item=verify(text)
    assert item.status==("UNCLEAR" if same else "CONFIRMED")
    if same: assert item.reason=="Stated tentatively" and item.clarification_needed

def test_clear_before_hedge():
    assert verify("Build a dashboard and maybe add reports.").status=="CONFIRMED"

from app.services.contradictions import detect_conflicts,scope_warning
from app.services.local_analysis import run_local_analysis
from app.schemas.request import AnalyzeRequest

@pytest.mark.parametrize("source,title",[
 ("Fixed budget of ₹5000. We have an open budget.","Budget"),
 ("Budget is USD 650. Budget is flexible.","Budget"),
 ("No admin. Add an admin dashboard.","Admin access"),
 ("Without admin, but include an admin panel.","Admin access"),
 ("Deliver by 10 May 2027. Deadline is 15 May 2027.","Deadline"),
 ("Delivery date: 2027-04-01. Due on April 5, 2027.","Deadline"),
 ("No payment. Add checkout.","Payment scope"),
 ("Without payments. Include payment integration.","Payment scope"),
 ("Simple app with login, search, chat, reports and notifications.","Scope warning"),
])
async def test_added_rules(source,title):
    response=await run_local_analysis(AnalyzeRequest(text=source))
    item=next(r for r in response.requirements if r.title==title)
    assert item.status=="UNCLEAR" and item.is_contradiction==(title!="Scope warning")
    assert len(item.evidence)==2 and all(e.quote in source and e.backend.verified for e in item.evidence)
    assert len([q for q in response.questions if item.id in q.requirement_ids])==1
    if title!="Scope warning":assert not response.brief.confirmed_scope

@pytest.mark.parametrize("source",[
 "No admin approval needed. Add an admin panel.",
 "No admin. Maybe add an admin dashboard.",
 "No payment details stored. Add checkout.",
 "No payment. No checkout.",
 "Budget is fixed. Budget is not flexible.",
 "Budget is flexible. Budget is flexible.",
 "Deadline is 2027-03-01. Deadline is 1 March 2027.",
 "Design deadline is 2027-03-01. Final deadline is 2027-04-01.",
 "Basic app with login, search, chat and reports.",
 "Minimal app with login, login, login, chat, chat.",
])
def test_no_false_warning(source):
    assert not detect_conflicts(source) and not scope_warning(source)

async def test_expanded_scripted_eval(monkeypatch):
    import io,json
    from contextlib import redirect_stdout
    from eval.run_eval import main
    monkeypatch.setattr("sys.argv",["run_eval"])
    stream=io.StringIO()
    with redirect_stdout(stream):await main()
    result=json.loads(stream.getvalue()[stream.getvalue().index("{\n"):])
    assert result["cases"]==30 and result["pipeline_errors"]==0
    assert result["contradictions_detected"]=="7/7"
    assert not any(v["false_confirmed"] for v in result["details"].values())

@pytest.mark.parametrize("text",["If possible, we need a dashboard.","Ideally, we need a dashboard.","We are thinking about a dashboard."])
def test_fronted_hedge(text):
    assert verify(text).reason=="Stated tentatively"

async def test_hedge_question_and_independent_clause():
    result=await run_local_analysis(AnalyzeRequest(text="Build a website. Maybe include a dashboard."))
    item=next(r for r in result.requirements if r.title=="Maybe include a dashboard")
    assert item.reason=="Stated tentatively"
    assert any(item.id in q.requirement_ids and "suggestion" in q.text for q in result.questions)

async def test_single_conflict_does_not_duplicate_questions():
    result=await run_local_analysis(AnalyzeRequest(text="No payment. Add checkout."))
    assert sum("payment" in q.text.lower() or "checkout" in q.text.lower() for q in result.questions)==1

def test_unrelated_quote_does_not_rescue_ideally():
    source="Ideally add a dashboard. Build a website."
    proposal=LLMRequirement(id="R1",title="Dashboard",status="CONFIRMED",
        evidence=[{"quote":"dashboard"},{"quote":"Build a website"}])
    assert verify_requirements(source,[proposal])[0].reason=="Stated tentatively"
