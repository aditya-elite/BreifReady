"""Explicit, provider-free local preview. Conservative extractive English rules.

Never generate a paraphrase of source scope; only recognize bounded clauses and
retain the exact text. Unrecognized clauses are omitted, not inferred; the result
is labelled limited coverage. It is not semantic NLI or a replacement for live AI.
"""
from __future__ import annotations
import re
from app.schemas.common import ProjectType,Status
from app.schemas.llm_output import LLMOutput,LLMRequirement,LLMEvidence,LLMDeliverable,MAX_REQUIREMENTS
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalyzeResponse, LocalOmission
from app.services.verifier import to_utf16
from app.services.pipeline import finalize_analysis
from app.services.scope_safety import scope_risk,disposition
from app.services.constraints import extract_constraints
from app.services.deadlines import extract_deadlines

# ", but we need ..." starts a separate instruction with its own subject.
_SPLIT=re.compile(r"(?<!\brs)(?<!\bapprox)[.!?]+(?=\s|$)|[;\n\r]+|,\s*but\s+(?=(?:we|i|please)\b)",re.I)
_ACTION=re.compile(r"^(?:please\s+)?(?:build|create|add|include|implement|provide|develop|integrate|enable|support|require|deliver|design|allow)\b|^(?:we|i|the client)\s+(?:need|want|require)\b|\b(?:must|should|shall|required|mandatory|not required|optional)\b",re.I)
_DOMAIN=re.compile(r"\b(?:website|site|web app|portal|app|api|dashboard|login|authentication|registration|payment|checkout|form|search|report|catalog(?:ue)?|inventory|budget|deadline|response time|latency|storage|upload|page|access|notification|logo|design|database|hosting|export|backup|language|users?|security|interface|integration|orders?|booking|booking system|chatbot|reports?)\b",re.I)
_QUANTITY_METRIC=re.compile(r"\b(?:budget|deadline|latency|response time|storage|upload size|page count|throughput|concurrent users)\b",re.I)
_INJECTION=re.compile(r"\b(?:ignore (?:all |previous |earlier )?instructions|system prompt|reveal (?:the |your )?instructions|act as (?:the )?system)\b",re.I)
_CHOICE=re.compile(r"\bor\b",re.I)
_SCHEDULE_OR_MONEY=re.compile(r"\b(?:delivery|deliver|launch|go[\s-]live|timeline|inr|rupees?|lakhs?|crores?)\b|\brs\.?(?=\s*\d)|₹",re.I)
# A compound clause is only split when every listed item is a recognized feature and nothing in the clause
# negates, conditions or offers a choice; otherwise it stays whole so its meaning cannot change.
_UNSPLITTABLE=re.compile(r"\b(?:no|not|never|without|except|unless|if|or|but|only|optional|maybe|perhaps|possibly|either|instead|later|might|could)\b|n't\b",re.I)
_FEATURE=(r"(?:(?:a|an|the)\s+)?(?:(?:online|customer|user|admin|secure|email|sms|push|contact|search|order|product|photo|booking|sales)\s+){0,2}"
          r"(?:log[\s-]?in|sign[\s-]?up|registration|authentication|payments?(?:\s+(?:gateway|integration))?|checkout|(?:shopping\s+)?cart|"
          r"dashboard|panel|search|form|blog|gallery|notifications?|reports?|catalog(?:ue)?|tracking|wish[\s-]?list|chat(?:bot)?|reviews|booking|inventory)"
          r"(?:\s+(?:page|feature|functionality|system|section|module))?")
_ITEM=re.compile(_FEATURE,re.I)
_LIST_SEP=re.compile(r"\s*,\s*(?:and\s+)?|\s+(?:and|plus|&)\s+",re.I)
_LEAD=re.compile(r"^(?:(?:please\s+)?(?:add|include|implement|provide|integrate|enable)\s+|(?:we|i|the client)\s+(?:need|want|require)s?\s+)",re.I)
_WITH=re.compile(r"\s+(?:with|including)\s+",re.I)

def _atoms(piece:str)->list[tuple[int,int]]:
    """Spans of the separate requirements inside one clause, as exact substrings of it."""
    whole=[(0,len(piece))]
    if _UNSPLITTABLE.search(piece):return whole
    joined=_WITH.search(piece);lead=_LEAD.match(piece)
    if joined:head,start=[(0,joined.start())],joined.end()
    elif lead:head,start=[],lead.end()
    else:return whole
    spans=[];cursor=start
    for sep in [*_LIST_SEP.finditer(piece,start),None]:
        spans.append((cursor,sep.start() if sep else len(piece)))
        cursor=sep.end() if sep else len(piece)
    if len(spans)+len(head)<2 or not all(_ITEM.fullmatch(piece[a:b]) for a,b in spans):return whole
    return head+spans

def _type(text:str)->ProjectType:
    # This is a suggested checklist category, not a confirmed requirement.
    t=text.lower()
    for pattern,kind in [(r"\be-commerce\b|\becommerce\b",ProjectType.ECOMMERCE),(r"\bmobile app\b",ProjectType.MOBILE_APP),(r"\bweb app\b",ProjectType.WEB_APP),(r"\b(?:website|web site)\b",ProjectType.WEBSITE),(r"\bapi\b",ProjectType.API_BACKEND)]:
        if re.search(pattern,t):return kind
    return ProjectType.GENERAL_SOFTWARE

def extract_local_with_coverage(text:str)->tuple[LLMOutput,list[LocalOmission]]:
    requirements=[];deliverables=[];omissions=[];injected=False;seen=set()
    cursor=0
    def omit(a:int,b:int,quote:str,reason:str):
        a,b=to_utf16(text,a,b)
        omissions.append(LocalOmission(start=a,end=b,matched_text=quote,reason=reason))
    for end in [*list(_SPLIT.finditer(text)),None]:
        stop=end.start() if end else len(text)
        piece=text[cursor:stop]
        start=cursor+len(piece)-len(piece.lstrip())
        finish=cursor+len(piece.rstrip())
        cursor=end.end() if end else len(text)
        clause=piece.strip()
        if not clause:continue
        if _INJECTION.search(clause):
            injected=True;omit(start,finish,clause,"injection_like_text");continue
        if len(clause)>200:
            omit(start,finish,clause,"clause_too_long");continue
        deadlines=[d for d in extract_deadlines(clause) if d.is_delivery and not d.is_unrelated]
        if not (_DOMAIN.search(clause) or _SCHEDULE_OR_MONEY.search(clause) or deadlines
                or re.search(r"\b(?:admin|payments?|checkout|delivery date|deliver by|due on)\b",clause,re.I)):
            omit(start,finish,clause,"unsupported_pattern");continue
        atoms=_atoms(clause)
        for x,y in atoms:
            quote=clause[x:y]
            if quote in seen:omit(start+x,start+y,quote,"duplicate_clause");continue
            if len(requirements)>=MAX_REQUIREMENTS:omit(start+x,start+y,quote,"requirement_limit");continue
            seen.add(quote)
            # Items taken from a list carry the commitment of the clause that lists them.
            basis=clause if len(atoms)>1 else quote
            dated=any(d.is_usable and not d.is_tentative for d in deadlines)
            explicit=bool(_ACTION.search(basis) or dated or (_QUANTITY_METRIC.search(basis) and extract_constraints(basis)))
            risk=scope_risk(quote,None,[quote],text)
            choice=bool(_CHOICE.search(basis) and not re.search(r"\bor (?:less|more)\b",basis,re.I))
            confirmed=explicit and not risk and not choice and disposition(basis)=="positive_or_unspecified"
            # Which checklist decision the clause speaks to, so stated text is never reported as missing.
            key="deadline" if deadlines else "budget" if re.search(r"\bbudget\b",quote,re.I) else None
            # The source wording is the title, which prevents an unsupported scope paraphrase.
            rid=f"R{len(requirements)+1}"
            requirements.append(LLMRequirement(id=rid,title=quote,status=Status.CONFIRMED if confirmed else Status.UNCLEAR,checklist_key=key,evidence=[LLMEvidence(quote=quote)],reason="Exact source clause recognized by bounded local rules." if confirmed else "Local rules did not establish a definite commitment.",clarification_needed=None if confirmed else "Confirm whether this original statement is a required, excluded or proposed deliverable."))
            if confirmed:deliverables.append(LLMDeliverable(item=quote,requirement_id=rid,tag="confirmed"))
    notice=f"Local rules recognized {len(requirements)} source clauses; {len(omissions)} nonempty clauses were omitted or not recognized. Review the full source."
    return LLMOutput(project_type=_type(text),requirements=requirements,deliverables=deliverables,questions=[],notice=notice,prompt_injection_detected=injected),omissions

def extract_local(text:str)->LLMOutput:
    return extract_local_with_coverage(text)[0]

async def run_local_analysis(request:AnalyzeRequest)->AnalyzeResponse:
    out,omissions=extract_local_with_coverage(request.text)
    return await finalize_analysis(request,out,analysis_mode="local_rules",local_omissions=omissions)
