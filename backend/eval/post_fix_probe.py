"""Additional post-fix probe; synthetic author labels, no live extraction.
This result is retained unmodified even when cases expose limitations."""
import json
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements
CASES=[
("The site needs both Spanish and Portuguese.","The site needs both Spanish and Italian.",False),
("Managers may approve requests; staff may view requests.","Managers may view requests.",False),
("Build a website with a contact form.","Contact form",True),
("We need a calendar without reminders.","Calendar",True),
("We need a calendar without reminders.","Reminders",False),
("A future version may support export.","Export",False),
("Budget cannot exceed INR 10000.","Budget is INR 10000.",False),
("Storage capacity is 2 GiB.","Storage capacity is 2 GB.",False),
("Server response time below 0.25 seconds.","Server response time below 250 ms.",True),
("The new system must keep the legacy website's login.","Login",True),
("Visitors can browse products, employees can manage products.","Visitors can manage products.",False),
("Checkout is subject to approval.","Checkout",False),
("Use PostgreSQL.","Use MySQL.",False),
("We need three reports.","We need four reports.",False),
("Website must support screen readers.","Website must support screen readers.",True),
]
rows=[]
for i,(source,claim,expected) in enumerate(CASES,1):
 raw=LLMRequirement(id="R1",title=claim,status="CONFIRMED",evidence=[{"quote":source}])
 r=verify_requirements(source,[raw])[0]
 actual=r.status=="CONFIRMED"
 rows.append(dict(id=i,source=source,claim=claim,expected=expected,actual=actual,passed=actual==expected,reason=r.reason))
print(json.dumps(dict(mode="post-fix developer-authored synthetic probe, not independent human annotation",total=len(rows),passed=sum(r["passed"] for r in rows),results=rows),indent=2))
