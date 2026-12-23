"""Deterministic quantitative constraint extraction; exact Decimal arithmetic.
No currency conversion and no assumption that two different metrics are comparable.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_CCY = r"(?:US\$|USD|INR|EUR|GBP|₹|\$|€|£|rupees?)"
_UNIT = r"(?:milliseconds?|msecs?|ms|seconds?|secs?|s|minutes?|mins?|hours?|hrs?|days?|weeks?|pages?|users?|requests?\s*(?:/s|per\s+second)|(?:kib|mib|gib|kb|mb|gb|bytes?)|%)"
_PATTERN = re.compile(rf"(?P<currency>{_CCY})\s*(?P<money>{_NUM})(?!\d|[.,]\d)|(?<![\w.])(?P<num>{_NUM})\s*(?P<suffix>{_CCY}|{_UNIT})(?![\w])", re.I)
_CURRENCIES = {"₹":"INR","inr":"INR","rupee":"INR","rupees":"INR","usd":"USD","us$":"USD","$":"DOLLAR_SYMBOL","eur":"EUR","€":"EUR","gbp":"GBP","£":"POUND_SYMBOL"}
_COMPARATORS = [
 (r"\b(?:must\s+not\s+exceed|cannot\s+exceed|can\s+not\s+exceed|not\s+exceed|no\s+more\s+than|at\s+most|up\s+to|maximum(?:\s+of)?|within)\s*$|≤\s*$|<=\s*$","le"),
 (r"\b(?:less\s+than|under|below)\s*$|<\s*$","lt"),
 (r"\b(?:at\s+least|minimum(?:\s+of)?|no\s+less\s+than)\s*$|≥\s*$|>=\s*$","ge"),
 (r"\b(?:more\s+than|over|above)\s*$|>\s*$","gt"),
 (r"\b(?:around|about|approximately|roughly)\s*$|~\s*$","approx"),
]
@dataclass(frozen=True)
class Constraint:
    metric: str
    comparator: str
    value: Decimal
    unit: str
    canonical_value: Decimal
    canonical_unit: str
    source: str
    start: int
    end: int

def _unit(unit: str) -> tuple[str,str,Decimal]:
    u=unit.lower().strip()
    if u in _CURRENCIES: return "money",_CURRENCIES[u],Decimal(1)
    if u in ("ms","msec","msecs","millisecond","milliseconds"): return "time","ms",Decimal(1)
    if u in ("s","sec","secs","second","seconds"): return "time","ms",Decimal(1000)
    if u in ("min","mins","minute","minutes"): return "time","ms",Decimal(60000)
    if u in ("hr","hrs","hour","hours"): return "time","ms",Decimal(3600000)
    if u in ("day","days"): return "time","ms",Decimal(86400000)
    if u in ("week","weeks"): return "time","ms",Decimal(604800000)
    if u in ("kb","mb","gb","kib","mib","gib","byte","bytes"):
        power={"kb":1000,"mb":1000000,"gb":1000000000,"kib":1024,"mib":1048576,"gib":1073741824,"byte":1,"bytes":1}
        return "data_size","bytes",Decimal(power[u])
    if u.startswith("request"): return "throughput","requests/s",Decimal(1)
    if u.startswith("page"): return "page_count","pages",Decimal(1)
    if u.startswith("user"): return "user_count","users",Decimal(1)
    return "percentage","%",Decimal(1)

def extract_constraints(text: str) -> list[Constraint]:
    results=[]
    for m in _PATTERN.finditer(text):
        # Avoid interpreting the second fragment of a malformed numeric grouping.
        if m.start() and text[m.start()-1] in "0123456789.,": continue
        raw_num=m.group("money") or m.group("num"); raw_unit=m.group("currency") or m.group("suffix")
        try: value=Decimal(raw_num.replace(",",""))
        except InvalidOperation: continue
        if not value.is_finite() or value < 0: continue
        metric,canonical_unit,factor=_unit(raw_unit)
        pre=text[max(0,m.start()-55):m.start()]
        # narrow context; cannot associate a quantity with an unrelated earlier metric
        context=re.split(r"[;.!?\n]|,\s+(?=[A-Za-z])", pre)[-1].lower()
        if metric=="money":
            metric="budget" if re.search(r"\bbudget\b",context) else "money"
        elif metric=="data_size":
            if re.search(r"\b(?:upload|attachment|file size)\b",context): metric="upload_size"
            elif re.search(r"\b(?:storage|disk|capacity)\b",context): metric="storage"
        elif metric=="time":
            if re.search(r"\b(?:response|latency|load time|loading|timeout)\b",context): metric="latency"
            elif re.search(r"\b(?:deadline|deliver|delivery|duration|complete|ship)\b",context): metric="delivery_duration"
        op="eq"
        start=m.start()
        for pattern, cmp in _COMPARATORS:
            match=re.search(pattern, pre, re.I)
            if match:
                op=cmp; start=max(0,m.start()-len(pre))+match.start(); break
        # Explicit postfix comparator.
        tail=text[m.end():m.end()+12]
        post=re.match(r"\s*(or less|or more|maximum|minimum)\b",tail,re.I)
        end=m.end()
        if post and op=="eq":
            op="le" if post.group(1).lower() in ("or less","maximum") else "ge"
            end=m.end()+post.end()
        # Range is deliberately not normalized to two equalities.
        if re.search(r"\b(?:between|from)\s+(?:(?:₹|\$|USD|INR|EUR)\s*)?\d+[\d,.]*(?:\s*\w+)?\s*(?:and|to|[-–])\s*$|\bbetween\s*$",pre,re.I):
            op="range_review"
        if re.match(r"\s*(?:and|to|[-–])\s*(?:₹|\$|USD|INR|EUR)?\s*\d", text[m.end():],re.I) and re.search(r"\b(?:between|from)\b",context):
            op="range_review"
        results.append(Constraint(metric,op,value,raw_unit, value*factor,canonical_unit,text[start:end],start,end))
    return results

def comparable(a:Constraint,b:Constraint)->bool:
    # Generic metric is not enough to assert equivalence across two specific metrics.
    return a.canonical_unit==b.canonical_unit and a.metric==b.metric

def constraint_risk(claim:str, evidence:str)->str|None:
    target=extract_constraints(claim)
    source=extract_constraints(evidence)
    if source and not target and re.search(r"\d", claim):
        return "A numeric claim dropped the source unit or currency."
    for a in target:
        if a.comparator in ("approx","range_review"):
            return "Numerical range or estimate requires explicit review."
        if not any(comparable(a,b) and a.canonical_value==b.canonical_value and a.comparator==b.comparator for b in source):
            return "Numerical constraint, comparator, metric, unit or currency does not match source evidence."
    return None

def incompatible(a:Constraint,b:Constraint)->bool:
    """Exact values and intervals only; estimates and unparsed ranges remain unresolved."""
    if not comparable(a,b) or a.comparator in ("approx","range_review") or b.comparator in ("approx","range_review"): return False
    def permits(c,v):
        return {"eq":v==c.canonical_value,"lt":v<c.canonical_value,"le":v<=c.canonical_value,"gt":v>c.canonical_value,"ge":v>=c.canonical_value}.get(c.comparator,True)
    if a.comparator=="eq":return not permits(b,a.canonical_value)
    if b.comparator=="eq":return not permits(a,b.canonical_value)
    lower=next((c for c in (a,b) if c.comparator in ("gt","ge")),None)
    upper=next((c for c in (a,b) if c.comparator in ("lt","le")),None)
    if lower is None or upper is None:return False
    return lower.canonical_value>upper.canonical_value or (lower.canonical_value==upper.canonical_value and (lower.comparator=="gt" or upper.comparator=="lt"))
