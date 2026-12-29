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
from app.services.scope_safety import VAGUE,scope_risk,disposition
from app.services.constraints import extract_constraints
from app.services.deadlines import extract_deadlines
from app.services.injection import contains_injection,genuine_parts
from app.services.language import PROJECT_WORDS,concepts_in,detect_language,is_exclusion,is_firm_request,read_clause,split_clauses

# ", but we need ..." starts a separate instruction with its own subject.
_SPLIT=re.compile(r"(?<!\brs)(?<!\bapprox)[.!?\u0964]+(?=\s|$)|[;\n\r]+|,\s*but\s+(?=(?:we|i|please)\b)",re.I)
_GREETING=re.compile(r"^(?:(?:hi|hello|hey|dear|namaste|vanakkam|good (?:morning|afternoon|evening))(?:\s+(?:there|team|sir|madam|all|everyone))?\s*[,!.\-:]+\W*)",re.I)
# "..., and refunds need manager approval": a new subject with its own verb is a separate requirement.
_NEW_SUBJECT=re.compile(r",?\s+and\s+(?=(?:(?:the|all|our|every|each)\s+)?(?:[\w-]+\s+){1,3}(?:must|should|shall|needs?|has to|have to|can|will|is|are)\b)|,\s+(?=no\s+[\w-]+)|,\s+(?:and\s+)?(?=(?:maybe|perhaps|possibly)\b)",re.I)
_CONDITIONAL=re.compile(r"\b(?:if|when|once|unless|until|either|whether|provided|because|since|so that|or)\b",re.I)
_ACTION=re.compile(r"^(?:please\s+)?(?:build|create|add|include|implement|provide|develop|integrate|enable|support|require|deliver|design|allow)\b|^(?:we|i|the client)\s+(?:need|want|require)\b|\b(?:must|should|shall|required|mandatory|not required|optional|needs?\s+to|has\s+to|have\s+to)\b"
    r"|\b(?:users?|customers?|guests?|visitors?|admins?|members?|staff|managers?|patients?|students?|parents?)\s+(?:can|will|need)\b|^[\w\s-]{2,40}\s(?:is|are)\s(?:only\s)?(?:available|allowed)\b|^[\w\s-]{2,30}\sneeds?\s",re.I)
# "It should feel modern": a wish about look and feel. Worth recording, never precise enough to confirm.
_LOOK=re.compile(r"\b(?:site|website|app|design|page|it|everything|theme|store|portal)\b.{0,30}\b(?:look|looks|feel|feels|be|seem)\b.{0,20}\b[a-z-]{4,}\b",re.I)
_LOOK_WORD=re.compile(r"\b(?:look|looks|feel|feels)\b",re.I)
# A sentence that talks to the reader or about the conversation, not about the product.
_CHATTER=re.compile(r"\b(?:call me|meet(?:ing)?|talk|chat with (?:me|you)|let me know|get back|send me|thank|hope you|looking forward|quote me)\b",re.I)
_DOMAIN=re.compile(r"\b(?:offline|encrypt(?:ed|ion)?|back(?:ed)?[\s-]?up|mobile[\s-]friendly|browsers?|devices?|screen reader|uptime|refunds?|invoices?|coupons?|discounts?|guests?|visitors?|staff|platform|software|shop|store|website|site|web app|portal|app|api|dashboard|login|authentication|registration|payment|checkout|form|search|report|catalog(?:ue)?|inventory|budget|deadline|response time|latency|storage|upload|page|access|notification|logo|design|database|hosting|export|backup|language|users?|security|interface|integration|orders?|booking|booking system|chatbot|reports?)\b",re.I)
_QUANTITY_METRIC=re.compile(r"\b(?:budget|deadline|latency|response time|storage|upload size|page count|throughput|concurrent users)\b",re.I)
_CHOICE=re.compile(r"\bor\b",re.I)
_SCHEDULE_OR_MONEY=re.compile(r"\b(?:delivery|deliver|launch|go[\s-]live|timeline|inr|rupees?|lakhs?|crores?)\b|\brs\.?(?=\s*\d)|₹",re.I)
# A compound clause is only split when every listed item is a recognized feature and nothing in the clause
# negates, conditions or offers a choice; otherwise it stays whole so its meaning cannot change.
_UNSPLITTABLE=re.compile(r"\b(?:no|not|never|without|except|unless|if|or|but|only|optional|maybe|perhaps|possibly|either|instead|later|might|could)\b|n't\b",re.I)
_FEATURE=(r"(?:(?:a|an|the)\s+)?(?:(?:online|customer|user|admin|secure|email|sms|push|contact|search|order|product|photo|booking|sales)\s+){0,2}"
          r"(?:log[\s-]?in|sign[\s-]?up|registration|authentication|payments?(?:\s+(?:gateway|integration))?|checkout|(?:shopping\s+)?cart|"
          r"dashboard|panel|search|form|blog|gallery|notifications?|reports?|catalog(?:ue)?|tracking|wish[\s-]?list|chat(?:bot)?|reviews|booking|inventory|map|menu|calendar|newsletter|testimonials)"
          r"(?:\s+(?:page|feature|functionality|system|section|module))?")
_ITEM=re.compile(_FEATURE,re.I)
# Any short noun phrase may be a list item when the clause builds a product and nothing in the item reads as a verb.
_PRODUCT=re.compile(r"\b(?:build|create|develop|design|need|want|require|make|looking for)\b.*\b(?:website|site|app|application|portal|platform|store|shop|system|software|dashboard)\b",re.I)
_PHRASE=re.compile(r"(?:(?:a|an|the|our)\s+)?[\w'-]+(?:\s+[\w'-]+){0,3}",re.I)
_VERBISH=re.compile(r"\b(?:is|are|be|was|must|should|shall|can|will|that|which|who|to|by|only|after|before|when|needs?|has|have|shows?|works?|for|from|between|each|per|than|\d[\d,.]*)\b",re.I)
_LIST_SEP=re.compile(r"\s*,\s*(?:and\s+)?|\s+(?:and|plus|&)\s+",re.I)
_LEAD=re.compile(r"^(?:(?:please\s+)?(?:add|include|implement|provide|integrate|enable)\s+|(?:we|i|the client)\s+(?:need|want|require)s?\s+)",re.I)
_WITH=re.compile(r"\s+(?:with|including|jis(?:me|mein|mei))\s+",re.I)
_TAIL=re.compile(r"\s+(?:ho|hon|hona chahiye|hone chahiye|chahiye|hai)$",re.I)

def _separable(piece:str,items:list[str],headed:bool)->bool:
    """True only when every item can stand alone without changing the clause."""
    # "search and filter options": the last word belongs to every item, so splitting would lose it.
    if re.search(r"\s(?:options?|pages|features|sections?|tools?|themes?|colou?rs?|settings)$",items[-1],re.I) and any(len(x.split())==1 for x in items[:-1]):return False
    if all(_ITEM.fullmatch(x) for x in items):return True
    if not all(re.fullmatch(r"\d{1,4}\s+[A-Za-z]+",x) or _PHRASE.fullmatch(x) and not _VERBISH.search(x) for x in items):return False
    if headed and not _PRODUCT.search(piece):return False
    # "home, about and contact pages" and "black and white theme" share their last word; "invoices, refunds and coupons" does not.
    bare=[len(re.sub(r"^(?:a|an|the|our)\s+","",x,flags=re.I).split())==1 and not _ITEM.fullmatch(x) for x in items]
    return not any(bare) or (all(bare) and len(items)>2 and all(x.lower().endswith("s") for x in items))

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
    if joined and (tail:=_TAIL.search(piece,spans[-1][0])):spans[-1]=(spans[-1][0],tail.start())
    if len(spans)+len(head)<2 or not all(a<b for a,b in spans) or not _separable(piece,[piece[a:b] for a,b in spans],bool(head)):return whole
    return head+spans

def _constraint_halves(piece:str)->list[tuple[int,int]]:
    """"load within 2 seconds and support 500 users" holds two measurable limits, so it is two requirements."""
    for join in re.finditer(r"\s+and\s+(?=(?:support|handle|load|respond|allow|store|serve)\b)",piece,re.I):
        a,b=(0,join.start()),(join.end(),len(piece))
        if all(re.search(r"\d",piece[x:y]) for x,y in (a,b)) and not _UNSPLITTABLE.search(piece):return [a,b]
    return [(0,len(piece))]

_NATIVE_LEAD=re.compile(r"^(?:हमें|हमको|मुझे|எங்களுக்கு|எனக்கு|நமக்கு|humein|hume|hamein|mujhe|enakku|engalukku|namakku)\s+",re.I)
_NATIVE_WANT=re.compile(r"\s+(?:भी\s+)?(?:चाहिए|चाहिये|வேண்டும்|வேணும்|தேவை|venum|vendum|chah?iye)\W*$",re.I)
_NATIVE_SEP=re.compile(r"\s*,\s*(?:(?:और|மற்றும்|aur|and)\s+)?|\s+(?:और|மற்றும்|aur|and)\s+",re.I)

def _native_list(piece:str)->list[tuple[int,int]]:
    """"हमें लॉगिन, पेमेंट और रिपोर्ट चाहिए" lists separate features; each must be a short, recognized one."""
    whole=[(0,len(piece))]
    want=_NATIVE_WANT.search(piece)
    if not want:return whole
    lead=_NATIVE_LEAD.match(piece);cursor=lead.end() if lead else 0
    spans=[]
    for sep in [*_NATIVE_SEP.finditer(piece,cursor,want.start()),None]:
        spans.append((cursor,sep.start() if sep else want.start()))
        cursor=sep.end() if sep else cursor
    if len(spans)<2 or not all(a<b and len(piece[a:b].split())<=3 and len(concepts_in(piece[a:b]))==1 for a,b in spans):return whole
    return spans

def _sentences(text:str)->list[tuple[int,int]]:
    """Clause spans: sentences, then independent clauses inside them, as exact slices."""
    spans=[];cursor=0
    for end in [*_SPLIT.finditer(text),None]:
        a,b=cursor,end.start() if end else len(text)
        cursor=end.end() if end else len(text)
        greeting=_GREETING.match(text[a:b].lstrip())
        if greeting:a+=len(text[a:b])-len(text[a:b].lstrip())+greeting.end()
        if not text[a:b].strip():continue
        piece=text[a:b]
        if detect_language(piece)!="english":
            # The language reader separates "login chahiye, payment nahi chahiye"; a lone list stays whole.
            spans+=[(a+x,a+y) for x,y,_ in split_clauses(piece)]
            continue
        x=a
        if not _CONDITIONAL.search(piece):
            for cut in _NEW_SUBJECT.finditer(piece):
                if re.match(r"\s*(?:no|not|never|without)\b",text[x:a+cut.start()],re.I) and not re.match(r"(?:no|maybe|perhaps|possibly)\b",text[a+cut.end():],re.I):continue
                spans.append((x,a+cut.start()));x=a+cut.end()
        spans.append((x,b))
    return spans

_PROJECT_WISH=re.compile(r"\b(?:banana|banani|banwana|banwani) hai\b|\bbana (?:do|dijiye)\b|बनान[ाी] है|बना द",re.I)

def _type(text:str)->ProjectType:
    # This is a suggested checklist category, not a confirmed requirement.
    # "No mobile app is needed" must not make this a mobile app project.
    t=" . ".join(text[a:b] for a,b in _sentences(text) if not is_exclusion(read_clause(text,a,b))).lower()
    for pattern,kind in [(r"\be-commerce\b|\becommerce\b|\bonline (?:store|shop)\b|ऑनलाइन (?:दुकान|स्टोर)|ஆன்லைன் (?:கடை|ஸ்டோர்)",ProjectType.ECOMMERCE),(r"\bmobile app\b",ProjectType.MOBILE_APP),(r"\bweb app\b",ProjectType.WEB_APP),(r"\b(?:website|web site)\b|वेबसाइट|வெப்சைட்|இணையதள",ProjectType.WEBSITE),(r"\bapi\b",ProjectType.API_BACKEND)]:
        if re.search(pattern,t):return kind
    return ProjectType.GENERAL_SOFTWARE

def _clean_spans(text:str,omit)->list[tuple[int,int]]:
    """Sentence spans with the words aimed at the software cut out and reported; genuine requests beside them stay."""
    out=[]
    for a,b in _sentences(text):
        piece=text[a:b]
        start=a+len(piece)-len(piece.lstrip(" \t,"))
        finish=a+len(piece.rstrip(" \t,"))
        if not re.search(r"\w",text[start:finish]):continue
        if not contains_injection(text[start:finish]):
            out.append((start,finish));continue
        cursor=start
        for x,y in genuine_parts(text[start:finish]):
            if start+x>cursor:omit(cursor,start+x,"injection_like_text")
            out.append((start+x,start+y));cursor=start+y
        if cursor<finish:omit(cursor,finish,"injection_like_text")
    return out

def extract_local_with_coverage(text:str)->tuple[LLMOutput,list[LocalOmission]]:
    requirements=[];deliverables=[];omissions=[];injected=contains_injection(text);seen=set()
    def omit(a:int,b:int,reason:str):
        quote=text[a:b];a,b=to_utf16(text,a,b)
        omissions.append(LocalOmission(start=a,end=b,matched_text=quote,reason=reason))
    for start,finish in _clean_spans(text,omit):
        clause=text[start:finish]
        if len(clause)>200:
            omit(start,finish,"clause_too_long");continue
        reading=read_clause(clause,0,len(clause))
        foreign=reading["language"]!="english"
        concepts=set(reading["concepts"])
        kinds={v["kind"] for v in reading["values"]}
        deadlines=[d for d in extract_deadlines(clause) if d.is_delivery and not d.is_unrelated]
        # A date or "next month" only speaks to delivery when the clause is about finishing.
        about_delivery=bool(deadlines or ("deadline" in concepts_in(clause) and kinds&{"date","relative_date","duration"}))
        if _CHATTER.search(clause) and not concepts_in(clause):
            omit(start,finish,"unsupported_pattern");continue
        if not (_DOMAIN.search(clause) or _SCHEDULE_OR_MONEY.search(clause) or about_delivery or concepts or PROJECT_WORDS.search(clause)
                or re.search(r"\b(?:admin|payments?|checkout|delivery date|deliver by|due on)\b",clause,re.I)
                or (not foreign and re.search(r"\b(?:must|shall|support|supports)\b",clause,re.I))
                or (not foreign and _LOOK.search(clause) and (_LOOK_WORD.search(clause) or VAGUE.search(clause.lower())))
                or is_exclusion(reading) or (foreign and is_firm_request(reading,clause))):
            omit(start,finish,"unsupported_pattern");continue
        atoms=_atoms(clause)
        if len(atoms)==1:
            atoms=_constraint_halves(clause)
            # Only split when both halves stand on their own; otherwise the sentence stays whole.
            if any(scope_risk(clause[x:y],None,[clause[x:y]],text) for x,y in atoms):atoms=[(0,len(clause))]
        if len(atoms)==1 and foreign and is_firm_request(reading,clause):atoms=_native_list(clause)
        for x,y in atoms:
            quote=clause[x:y]
            if quote in seen:omit(start+x,start+y,"duplicate_clause");continue
            if len(requirements)>=MAX_REQUIREMENTS:omit(start+x,start+y,"requirement_limit");continue
            seen.add(quote)
            # Items taken from a list carry the commitment of the clause that lists them.
            basis=clause if len(atoms)>1 else quote
            money=bool(kinds&{"money","money_range"}) and "budget" in concepts and "pricing" not in concepts
            if foreign:
                explicit=is_firm_request(reading,clause) or bool(_ACTION.search(basis) or _PROJECT_WISH.search(basis)) and not (reading["hedged"] or reading["conditional"])
                explicit=explicit and "relative_date" not in kinds
            else:
                dated=any(d.is_usable and not d.is_tentative for d in deadlines)
                explicit=bool(_ACTION.search(basis) or dated or money or (_QUANTITY_METRIC.search(basis) and extract_constraints(basis)))
                explicit=explicit and not (about_delivery and not deadlines) and not _LOOK_WORD.search(basis)
            risk=scope_risk(quote,None,[quote],text)
            choice=bool(_CHOICE.search(basis) and not re.search(r"\bor (?:less|more)\b",basis,re.I))
            confirmed=explicit and not risk and not choice and not reading["question"] and disposition(basis)=="positive_or_unspecified"
            # Which checklist decision the clause speaks to, so stated text is never reported as missing.
            key="deadline" if about_delivery else "budget" if money or re.search(r"\bbudget\b",quote,re.I) or "budget" in concepts_in(quote) else None
            # The source wording is the title, which prevents an unsupported scope paraphrase.
            rid=f"R{len(requirements)+1}"
            relative="relative_date" in kinds
            why="Exact source clause recognized by bounded local rules." if confirmed else "Local rules did not establish a definite commitment."
            ask=None if confirmed else "Which exact calendar date is meant?" if about_delivery and relative else "Confirm whether this original statement is a required, excluded or proposed deliverable."
            requirements.append(LLMRequirement(id=rid,title=quote,status=Status.CONFIRMED if confirmed else Status.UNCLEAR,checklist_key=key,evidence=[LLMEvidence(quote=quote)],reason=why,clarification_needed=ask))
            if confirmed and not (key or "budget" in concepts):deliverables.append(LLMDeliverable(item=quote,requirement_id=rid,tag="confirmed"))
    notice=f"Local rules recognized {len(requirements)} source clauses; {len(omissions)} nonempty clauses were omitted or not recognized. Review the full source."
    return LLMOutput(project_type=_type(text),requirements=requirements,deliverables=deliverables,questions=[],notice=notice,prompt_injection_detected=injected),omissions

def extract_local(text:str)->LLMOutput:
    return extract_local_with_coverage(text)[0]

async def run_local_analysis(request:AnalyzeRequest)->AnalyzeResponse:
    out,omissions=extract_local_with_coverage(request.text)
    return await finalize_analysis(request,out,analysis_mode="local_rules",local_omissions=omissions)
