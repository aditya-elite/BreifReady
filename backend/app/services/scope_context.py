"""Conservative actor/phase/disposition identification. Not a full syntactic parser."""
from __future__ import annotations
import re
from app.services.textnorm import normalise

_ROLE_PATTERNS={
 "guest":r"\b(?:guests?|anonymous users?|visitors?)\b",
 "administrator":r"\b(?:admins?|administrators?)\b",
 "registered_user":r"\b(?:registered users?|signed.in users?|members?)\b",
 "customer":r"\b(?:customers?|buyers?|shoppers?)\b",
 "employee":r"\b(?:employees?|staff|workers?)\b",
 "moderator":r"\bmoderators?\b",
 "manager":r"\bmanagers?\b",
}
def actors(text:str)->tuple[str,...]:
    t=normalise(text)
    return tuple(k for k,v in _ROLE_PATTERNS.items() if re.search(v,t))
_LIMIT=r"(?:only|must|mandatory|restricted|exclusively|for)"
_NEAR=r"\W+(?:(?!with\b|and\b)\w+\W+){0,2}"
def restricted_roles(text:str)->set[str]:
    """Roles the wording is limited to ("for managers only", "customers must"). A role that merely appears in the
    same sentence ("a site for our bakery with customer login and reports") limits nothing else in it."""
    t=normalise(text)
    return {k for k,v in _ROLE_PATTERNS.items() if re.search(rf"\b{_LIMIT}{_NEAR}{v}|{v}{_NEAR}(?:only|must|mandatory|restricted|exclusively)\b",t)}
def phase(text:str)->str:
    t=normalise(text)
    m=re.search(r"\bphase\s+(one|two|three|four|\d+)\b",t)
    if m:return "phase_"+{"one":"1","two":"2","three":"3","four":"4"}.get(m.group(1),m.group(1))
    if re.search(r"\b(?:later|future|post.launch|next release|after (?:the |initial )?(?:website|launch|mvp|release))\b",t):return "future"
    if re.search(r"\b(?:mvp|initial release|at launch|for launch|first release)\b",t):return "initial"
    return "unspecified"
def distinct_context(a:str,b:str)->bool:
    aa,bb=set(actors(a)),set(actors(b))
    pa,pb=phase(a),phase(b)
    return (bool(aa and bb) and not aa.intersection(bb)) or (pa!="unspecified" and pb!="unspecified" and pa!=pb)


def historical(text: str) -> bool:
    """Existing-system state is not a requested new feature."""
    t=normalise(text)
    return bool(re.search(r"\b(?:current|existing|old|previous|legacy)\s+(?:website|site|app|application|system|platform|portal|store|shop|marketplace|product|service|dashboard|software|solution)\b.{0,60}\b(?:has|have|had|supports?|supported|uses?|used|contains?|contained|includes?|included|provides?|provided|offers?|offered)\b|\b(?:currently|already|previously)\s+(?:has|have|supports?|uses?|contains?|includes?|provides?|offers?|used|supported|included|provided|offered)\b",t)) and not bool(re.search(r"\b(?:must|should|retain|keep|continue|preserve|migrate)\b",t))

def later_phase(text: str) -> bool:
    p=phase(text)
    return p=="future" or (p.startswith("phase_") and p!="phase_1")


# Narrow action/actor pairing, only when the statement uses an explicit role + modal + action.
# Unrecognized grammar is left to other guards or human review.
_ACTIONS=r"browse|read|view|edit|delete|remove|approve|reject|create|upload|download|export|publish|manage|access|sign in|log in"
_PAIR=re.compile(r"\b(?P<role>guests?|visitors?|buyers?|shoppers?|administrators?|admins?|customers?|staff|employees?|managers?|moderators?|members?)\s+(?:can|may|must|should|shall|will|are allowed to)\s+(?P<action>"+_ACTIONS+r")\b",re.I)
def actor_actions(text:str)->set[tuple[str,str]]:
    pairs=set()
    for m in _PAIR.finditer(normalise(text)):
        role=actors(m.group("role"))
        if role:
            action={"read":"view","remove":"delete","log in":"sign in"}.get(m.group("action"),m.group("action"))
            pairs.add((role[0],action))
    return pairs
