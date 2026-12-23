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

_SPLIT=re.compile(r"[.!?]+(?=\s|$)|[;\n\r]+")
_ACTION=re.compile(r"^(?:please\s+)?(?:build|create|add|include|implement|provide|develop|integrate|enable|support|require|deliver|design|allow)\b|^(?:we|i|the client)\s+(?:need|want|require)\b|\b(?:must|should|shall|required|mandatory|not required|optional)\b",re.I)
_DOMAIN=re.compile(r"\b(?:website|site|web app|portal|app|api|dashboard|login|authentication|registration|payment|checkout|form|search|report|catalog(?:ue)?|inventory|budget|deadline|response time|latency|storage|upload|page|access|notification|logo|design|database|hosting|export|backup|language|users?|security|interface|integration|orders?|booking|booking system|chatbot|reports?)\b",re.I)
_QUANTITY_METRIC=re.compile(r"\b(?:budget|deadline|latency|response time|storage|upload size|page count|throughput|concurrent users)\b",re.I)
_INJECTION=re.compile(r"\b(?:ignore (?:all |previous |earlier )?instructions|system prompt|reveal (?:the |your )?instructions|act as (?:the )?system)\b",re.I)
_CHOICE=re.compile(r"\bor\b",re.I)

def _type(text:str)->ProjectType:
    # This is a suggested checklist category, not a confirmed requirement.
    t=text.lower()
    for pattern,kind in [(r"\be-commerce\b|\becommerce\b",ProjectType.ECOMMERCE),(r"\bmobile app\b",ProjectType.MOBILE_APP),(r"\bweb app\b",ProjectType.WEB_APP),(r"\b(?:website|web site)\b",ProjectType.WEBSITE),(r"\bapi\b",ProjectType.API_BACKEND)]:
        if re.search(pattern,t):return kind
    return ProjectType.GENERAL_SOFTWARE

def extract_local_with_coverage(text:str)->tuple[LLMOutput,list[LocalOmission]]:
    requirements=[];deliverables=[];omissions=[];injected=False;seen=set()
    cursor=0
    for end in [*list(_SPLIT.finditer(text)),None]:
        stop=end.start() if end else len(text)
        piece=text[cursor:stop]
        start=cursor+len(piece)-len(piece.lstrip())
        finish=cursor+len(piece.rstrip())
        cursor=end.end() if end else len(text)
        quote=piece.strip()
        if not quote:continue
        reason=None
        if _INJECTION.search(quote):
            injected=True;reason="injection_like_text"
        elif len(quote)>200:reason="clause_too_long"
        elif quote in seen:reason="duplicate_clause"
        elif len(requirements)>=MAX_REQUIREMENTS:reason="requirement_limit"
        elif not _DOMAIN.search(quote) and not re.search(r"\b(?:admin|payments?|checkout|delivery date|deliver by|due on)\b",quote,re.I):reason="unsupported_pattern"
        if reason:
            a,b=to_utf16(text,start,finish)
            omissions.append(LocalOmission(start=a,end=b,matched_text=quote,reason=reason))
            continue
        seen.add(quote)
        explicit=bool(_ACTION.search(quote) or (_QUANTITY_METRIC.search(quote) and extract_constraints(quote)))
        risk=scope_risk(quote,None,[quote],text)
        choice=bool(_CHOICE.search(quote) and not re.search(r"\bor (?:less|more)\b",quote,re.I))
        confirmed=explicit and not risk and not choice and disposition(quote)=="positive_or_unspecified"
        # Whole source clause as the title prevents an unsupported scope paraphrase.
        rid=f"R{len(requirements)+1}"
        requirements.append(LLMRequirement(id=rid,title=quote,status=Status.CONFIRMED if confirmed else Status.UNCLEAR,evidence=[LLMEvidence(quote=quote)],reason="Exact source clause recognized by bounded local rules." if confirmed else "Local rules did not establish a definite commitment.",clarification_needed=None if confirmed else "Confirm whether this original statement is a required, excluded or proposed deliverable."))
        if confirmed:deliverables.append(LLMDeliverable(item=quote,requirement_id=rid,tag="confirmed"))
    notice=f"Local rules recognized {len(requirements)} source clauses; {len(omissions)} nonempty clauses were omitted or not recognized. Review the full source."
    return LLMOutput(project_type=_type(text),requirements=requirements,deliverables=deliverables,questions=[],notice=notice,prompt_injection_detected=injected),omissions

def extract_local(text:str)->LLMOutput:
    return extract_local_with_coverage(text)[0]

async def run_local_analysis(request:AnalyzeRequest)->AnalyzeResponse:
    out,omissions=extract_local_with_coverage(request.text)
    return await finalize_analysis(request,out,analysis_mode="local_rules",local_omissions=omissions)
