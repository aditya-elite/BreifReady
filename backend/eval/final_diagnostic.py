"""Additional synthetic diagnostic authored after the main regression fixes.
Not a benchmark of live LLM extraction; candidate outcomes are manually labelled.
"""
import json
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements
from app.services.contradictions import detect_conflicts
CASES=[
("The portal must support Gujarati and Marathi.","The portal must support Gujarati and Bengali.",False),
("Customers can view orders and admins can delete orders.","Customers can delete orders.",False),
("Staff can approve refunds and managers can reject refunds.","Staff can reject refunds.",False),
("Storage is 1 GB.","Storage is 1000 MB.",True),
("Upload size must be below 5 MiB.","Upload size must be below 5 MB.",False),
("Upload size must be at most 10 MB.","Upload size must be at most 10000000 bytes.",True),
("Budget is between ₹10000 and ₹20000.","Budget is ₹20000.",False),
("Budget is approximately INR 3000.","Budget is INR 3000.",False),
("Only administrators can publish articles.","Administrators can publish articles.",True),
("A legacy portal supports payments.","Payment functionality",False),
("The portal has a catalog and will add search if approved.","Search functionality",False),
("Create an account dashboard without analytics.","Account dashboard",True),
("Create an account dashboard without analytics.","Analytics",False),
("Reports are required in phase 10.","Reports",False),
("Reports are required in phase 1.","Reports",True),
("Build a multilingual portal supporting Spanish and French.","Build a multilingual portal supporting Spanish and German.",False),
("Maximum latency is 0.5 seconds.","Maximum latency is 500 milliseconds.",True),
("Website must support visitors and customers.","Website must support visitors and employees.",False),
("Provide a registration screen.","Registration screen",True),
("The API must return JSON.","The API must return XML.",False),
("Build a portal with offline access.","Offline access",True),
("We require a logo but not a mobile application.","Mobile application",False),
("We require a logo but not a mobile application.","Logo",True,"We require a logo"),
("Use Stripe or PayPal pending confirmation.","Stripe",False),
("Use a web portal for managers.","Web portal for managers",True)
]
CONFLICTS=[
("Android only for managers. iOS only for employees.",False),
("Budget is USD 800. Budget is EUR 800.",True),
("Budget is USD 800 for admins. Budget is EUR 800 for guests.",False),
("Response time must be below 0.5 seconds. Response time must be at least 800 ms.",True),
("Response time must be at least 100 ms. Response time must be below 1 second.",False),
]
def main():
    rows=[]
    for i,(source,claim,expected,*q) in enumerate(CASES,1):
        raw=LLMRequirement(id="R1",title=claim,status="CONFIRMED",evidence=[{"quote":q[0] if q else source}])
        r=verify_requirements(source,[raw])[0]
        actual=r.status=="CONFIRMED"
        rows.append(dict(id=f"V{i}",source=source,claim=claim,expected=expected,actual=actual,passed=expected==actual,reason=r.reason))
    for i,(source,expected) in enumerate(CONFLICTS,1):
        actual=bool(detect_conflicts(source))
        rows.append(dict(id=f"C{i}",source=source,expected=expected,actual=actual,passed=expected==actual))
    print(json.dumps(dict(mode="developer-written synthetic post-fix diagnostic; not independently labelled or live",total=len(rows),passed=sum(x["passed"] for x in rows),results=rows),indent=2))
if __name__=="__main__":main()
