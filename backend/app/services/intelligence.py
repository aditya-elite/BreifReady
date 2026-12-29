"""Build explainable, source-linked insights using deterministic rules.
Dependencies and acceptance criteria are explicitly recommendations, not commitments.
"""
import re
from app.schemas.intelligence import IntelligenceReport, Insight, ConstraintRecord, Node, Edge, RankedQuestion
from app.services.constraints import extract_constraints
from app.services.scope_context import actors, phase, later_phase, historical
from app.schemas.common import Status
from app.services.language import concepts_in
from app.services.scope_safety import disposition as classify_disposition

def build_intelligence(requirements, questions, deliverables, mode="deterministic"):
    insights, constraints, nodes, edges = [], [], [], []
    titles={}
    blockers=[]
    for r in requirements:
        nodes.append(Node(id=r.id,label=r.title,kind="requirement"))
        if not r.is_exclusion: titles[r.id]=r.title.lower()
        evidence=[e for e in (r.evidence or []) if e.backend.verified and e.backend.start is not None]
        quotes=" ".join(e.backend.matched_text or e.quote for e in evidence)
        disposition="required" if r.status==Status.CONFIRMED else "missing" if r.status==Status.MISSING else "contradicted" if r.is_contradiction else "unclear"
        if r.status==Status.UNCLEAR and not r.is_contradiction:
            if r.is_exclusion: disposition="excluded"
            elif classify_disposition(quotes)=="potential_exclusion": disposition="possible_exclusion"
            if historical(quotes): disposition="historical_context"
            if re.search(r"\b(?:only if|provided that|if approved|subject to|depending on)\b",quotes,re.I): disposition="conditional"
            elif later_phase(quotes) or re.search(r"\b(?:will be evaluated|might consider|future phase)\b",quotes,re.I): disposition="future_consideration"
            elif not r.is_exclusion and re.search(r"\b(?:not required|not needed|exclude|out of scope|no need|not a)\b",quotes,re.I): disposition="possible_exclusion"
            elif re.search(r"\b(?:optional|nice to have|may consider|could add)\b",quotes,re.I): disposition="optional_or_proposed"
        category="non_functional" if re.search(r"\b(?:budget|latency|response time|performance|security|deadline|availability|accessibility|throughput)\b",r.title,re.I) else "functional_candidate"
        # Unknown categories are intentionally not asserted as facts.
        acceptance=None
        if r.status==Status.CONFIRMED:
            quantities=extract_constraints(r.title+" "+(r.description or ""))
            operators={"eq":"equals","le":"is at most","lt":"is below","ge":"is at least","gt":"is above"}
            checks=[f"{c.metric.replace('_',' ')} {operators[c.comparator]} {c.value} {c.unit}" for c in quantities if c.comparator in operators]
            if checks:
                acceptance="Given the applicable implementation and an agreed test setup, when the stated metric is measured, then "+ "; ".join(checks)+". Test conditions require client approval."
            else:
                acceptance=f"Given the delivered functionality described in {r.id}, when the reviewer exercises the stated behavior, then verify that the result matches the linked client wording for {r.title}. Specific test cases require approval."
        condition=quotes if disposition in ("conditional","possible_exclusion","future_consideration","historical_context") else None
        insights.append(Insight(requirement_id=r.id,disposition=disposition,category=category,verification="heuristic_supported" if r.status==Status.CONFIRMED else "conflicting_evidence" if r.is_contradiction else "inconclusive",actors=list(actors(quotes)),phase=phase(quotes),clarification_status="not_required_by_engine" if r.status==Status.CONFIRMED else "stated_by_client" if r.is_exclusion else "open",condition_or_exception=condition,acceptance_proposal=acceptance))
        for e in evidence:
            q=e.backend.matched_text or e.quote
            for c in extract_constraints(q):
                v=str(c.canonical_value)
                offset=e.backend.start+len(q[:c.start].encode("utf-16-le","surrogatepass"))//2
                end=e.backend.start+len(q[:c.end].encode("utf-16-le","surrogatepass"))//2
                constraints.append(ConstraintRecord(id=f"C{len(constraints)+1}",requirement_id=r.id,metric=c.metric,comparator=c.comparator,value=str(c.value),unit=c.unit,canonical_value=v,canonical_unit=c.canonical_unit,lower_bound=v if c.comparator in ("eq","ge","gt") else None,upper_bound=v if c.comparator in ("eq","le","lt") else None,actors=list(actors(q)),phase=phase(q),quote=c.source,evidence_start=offset,evidence_end=end))
    patterns=[(r"\b(?:admin dashboard|account dashboard|user profile)\b",r"\b(?:login|authentication|sign.in)\b","Authenticated views may depend on access decisions."),(r"\bcheckout\b",r"\b(?:payment|stripe|gateway)\b","Checkout may depend on payment decisions."),(r"\b(?:payment|stripe|gateway)\b",r"\b(?:currency|budget)\b","Payment implementation may depend on currency or budget decisions.")]
    for dependent, prerequisite, reason in patterns:
        for a,t in titles.items():
            if not re.search(dependent,t): continue
            for b,u in titles.items():
                if a!=b and re.search(prerequisite,u) and not any(e.source==a and e.target==b for e in edges):
                    edges.append(Edge(source=a,target=b,relation="depends_on",inferred=True,rationale=reason))
    # The client's own ordering ("payment only after login") is an explicit link, not an inference.
    concepts={r.id:set(concepts_in(r.title)) for r in requirements if r.status!=Status.MISSING and not r.is_exclusion}
    def link(a,b,inferred,reason):
        if a!=b and not any(e.source==a and e.target==b and e.relation=="depends_on" for e in edges):
            edges.append(Edge(source=a,target=b,relation="depends_on",inferred=inferred,rationale=reason))
    for r in requirements:
        if r.status!=Status.CONFIRMED: continue
        stated=re.search(r"^(?P<what>.+?)\b(?:only after|only once|after|requires?|depends on|needs)\b(?P<first>.+)$",r.title,re.I)
        if stated:
            what,first=set(concepts_in(stated.group("what"))),set(concepts_in(stated.group("first")))
            for other,known in concepts.items():
                if other!=r.id and len(known)==1 and known<=first-what: link(r.id,other,False,"The client's wording makes this depend on it.")
    for dependent,prerequisite,reason in (("dashboard","login","An admin area usually needs sign-in."),("wishlist","login","A saved list usually needs an account.")):
        for a,known in concepts.items():
            if dependent in known:
                for b,other in concepts.items():
                    if prerequisite in other: link(a,b,True,reason)
    ranks=[]
    for q in questions:
        nodes.append(Node(id=q.id,label=q.text,kind="question"))
        direct=set(q.requirement_ids)
        for rid in sorted(direct):
            edges.append(Edge(source=q.id,target=rid,relation="clarifies",inferred=False,rationale="Explicit question link."))
        impacted=set(direct)
        while True:
            more={e.source for e in edges if e.relation=="depends_on" and e.target in impacted}
            if more<=impacted: break
            impacted|=more
        conflicts=sum(r.is_contradiction for r in requirements if r.id in direct)
        base={"HIGH":3,"MEDIUM":2,"LOW":1}[q.priority]
        score=base+2*conflicts+len(impacted-direct)
        ranks.append(RankedQuestion(question_id=q.id,score=score,affected_requirements=sorted(impacted),rationale=f"Base priority {base}; conflict bonus {2*conflicts}; inferred downstream {len(impacted-direct)}. Ranking, not probability."))
        if q.priority=="HIGH": blockers.append(q.id)
    for d in deliverables:
        nodes.append(Node(id=d.id,label=d.item,kind="deliverable"))
        if d.requirement_id: edges.append(Edge(source=d.id,target=d.requirement_id,relation="implements",inferred=False,rationale="Existing deliverable link; not an approval."))
    return IntelligenceReport(verification_mode=mode,requirements=insights,constraints=constraints,nodes=nodes,edges=edges,priorities=sorted(ranks,key=lambda x:(-x.score,x.question_id)),blockers=blockers)
