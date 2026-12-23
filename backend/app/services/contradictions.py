"""Deterministic contradiction detection.

The model is asked to flag contradictions, but a safety net that does not depend on it is cheap for the
clear-cut cases. Each rule finds two statements in the ORIGINAL text that cannot both be true. The quotes
returned are exact substrings of the original, so they always pass quote verification.

Only high-precision patterns are included. Subtle contradictions are left to the model; anything the
model flags is preserved as-is. The code never chooses a side.
"""
from __future__ import annotations

import re
from datetime import datetime
from app.services.deadlines import extract_deadlines
from app.services.tentative import HEDGE
from dataclasses import dataclass
from app.services.scope_safety import evidence_contexts, NEG, OPTIONAL, CLAUSE
from app.services.scope_context import distinct_context
from app.services.constraints import extract_constraints, incompatible

_NUM_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
}


@dataclass(frozen=True)
class Conflict:
    key: str  # stable rule id
    title: str
    quotes: tuple[str, str]  # exact substrings of the original text
    clarification: str
    question: str
    topic: str
    checklist_key: str | None  # checklist item this conflict addresses (so it is not also "missing")
    topic_words: tuple[str, ...]  # CONFIRMED items mentioning these are merged into the conflict


_ONE_PAGE = re.compile(r"\b(?:one|single|1)[\s-]+page(?:r)?\b(?!\s+(?:app|application|apps|spa)\b)", re.I)
_MULTI_PAGES = re.compile(
    r"\b(?:(?P<n>\d{1,3}|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"
    r"(?:\s+(?:separate|different|distinct|individual|static|dynamic))*\s+pages?"
    r"|multi[\s-]?page|multiple\s+pages)\b",
    re.I,
)
_NO_LOGIN = re.compile(
    r"\b(?:no|without|don'?t\s+need|do\s+not\s+need|not\s+need(?:ed)?)\s+(?:a\s+|any\s+|user\s+)?"
    r"(?:login|log[\s-]?in|sign[\s-]?in|sign[\s-]?up|authentication|user\s+accounts?|accounts?|registration)\b",
    re.I,
)
_LOGIN = re.compile(
    r"\b(?:login|log[\s-]?in|sign[\s-]?in|sign[\s-]?up|user\s+accounts?|user\s+authentication|registration)\b", re.I
)
_ANDROID_ONLY = re.compile(r"\b(?:android[\s-]+only|only\s+(?:for\s+)?android)\b", re.I)
_IOS_ONLY = re.compile(r"\b(?:ios[\s-]+only|iphone[\s-]+only|only\s+(?:for\s+)?(?:ios|iphone))\b", re.I)
_IOS = re.compile(r"\b(?:ios|iphone|ipad|app\s+store)\b", re.I)
_ANDROID = re.compile(r"\b(?:android|google\s+play|play\s+store)\b", re.I)


def _context_at(text: str, start: int, end: int) -> str:
    """Use the specific occurrence, not every repeated token elsewhere."""
    before=0
    for match in CLAUSE.finditer(text):
        if match.end() <= start:
            before=match.end()
        elif match.start() >= end:
            return text[before:match.start()].strip()
    return text[before:].strip()

def _pages_conflict(text: str) -> Conflict | None:
    one = _ONE_PAGE.search(text)
    if not one:
        return None
    for m in _MULTI_PAGES.finditer(text):
        if m.start() < one.end() and one.start() < m.end():
            continue  # overlapping match, not a second statement
        n = m.group("n")
        count = None
        if n:
            count = int(n) if n.isdigit() else _NUM_WORDS.get(n.lower())
        if n and count is not None and count < 2:
            continue
        if distinct_context(_context_at(text,one.start(),one.end()),_context_at(text,m.start(),m.end())) or OPTIONAL.search(_context_at(text,m.start(),m.end()).lower()) or NEG.search(_context_at(text,m.start(),m.end()).lower()):
            continue
        return Conflict(
            key="pages",
            title="Number of pages",
            quotes=(one.group(0), m.group(0)),
            clarification="Is this a single-page site or a multi-page site, and how many pages are needed?",
            question="You mention both a one-page site and several pages. Which do you want, and how many pages should there be?",
            topic="whether it is a one-page or multi-page site",
            checklist_key="pages",
            topic_words=("page",),
        )
    return None


def _login_conflict(text: str) -> Conflict | None:
    neg = _NO_LOGIN.search(text)
    if not neg:
        return None
    for m in _LOGIN.finditer(text):
        if neg.start() <= m.start() < neg.end():
            continue
        # Only a separate affirmative statement is a clear conflict; lists and exclusions are not.
        prefix = text[neg.end():m.start()]
        if not re.search(r"[.!?;]|\b(?:but|however|yet|also)\b", prefix, re.I):
            continue
        positive_context = _context_at(text,m.start(),m.end())
        negative_context = _context_at(text,neg.start(),neg.end())
        if distinct_context(negative_context,positive_context) or NEG.search(positive_context.lower()) or OPTIONAL.search(positive_context.lower()):
            continue  # the word inside the negation itself
        return Conflict(
            key="login",
            title="User login",
            quotes=(neg.group(0), m.group(0)),
            clarification="Should users be able to log in or register, or should the product work without accounts?",
            question="You mention both having no login and a login/account feature. Should users be able to sign in or not?",
            topic="whether users need to log in",
            checklist_key="auth_methods",
            topic_words=("login", "log in", "log-in", "sign in", "sign-in", "sign up", "account", "authentication", "registration"),
        )
    return None


def _platform_conflict(text: str) -> Conflict | None:
    android_only, ios_only = _ANDROID_ONLY.search(text), _IOS_ONLY.search(text)
    if android_only:
        for m in _IOS.finditer(text):
            if not (android_only.start() <= m.start() < android_only.end()) and not distinct_context(_context_at(text,android_only.start(),android_only.end()),_context_at(text,m.start(),m.end())) and not any(NEG.search(c) or OPTIONAL.search(c) for c in evidence_contexts(text, m.group(0))):
                return _platform(android_only.group(0), m.group(0))
    if ios_only:
        for m in _ANDROID.finditer(text):
            if not (ios_only.start() <= m.start() < ios_only.end()) and not distinct_context(_context_at(text,ios_only.start(),ios_only.end()),_context_at(text,m.start(),m.end())) and not any(NEG.search(c) or OPTIONAL.search(c) for c in evidence_contexts(text, m.group(0))):
                return _platform(ios_only.group(0), m.group(0))
    return None


def _platform(a: str, b: str) -> Conflict:
    return Conflict(
        key="platform",
        title="Target platforms",
        quotes=(a, b),
        clarification="Which platforms must be supported: Android only, iOS only, or both?",
        question="You mention a single platform and also another one. Which platforms should the app support?",
        topic="which platforms to support",
        checklist_key="platforms",
        topic_words=("android", "ios", "iphone", "platform"),
    )


_BUDGET = re.compile(r"\bbudget\s*(?:is|of|:|=)\s*(?P<currency>₹|INR|\$|USD|€|EUR)\s*(?P<amount>\d[\d,]*(?:\.\d+)?)", re.I)
_DEADLINE = re.compile(r"\bdeadline\s*(?:is|:|=)\s*(?P<date>\d{4}-\d{2}-\d{2})\b", re.I)

def _exact_conflict(text: str, pattern: re.Pattern, key: str, title: str, words: tuple[str, ...]) -> Conflict | None:
    hits = []
    for m in pattern.finditer(text):
        context=_context_at(text,m.start(),m.end()).lower()
        if NEG.search(context) or OPTIONAL.search(context) or re.search(r"\b(?:instead|revised|updated|changed|previously|originally|phase)\b",context):
            continue
        if key == "budget":
            currency = {"₹": "inr", "$": "dollar_symbol", "€": "eur"}.get(m.group("currency"), m.group("currency").lower())
            from decimal import Decimal
            signature = (currency, Decimal(m.group("amount").replace(",", "")))
        else:
            signature = ("date", m.group("date"))
        hits.append((signature, m.group(0),context))
    for i, (a, q1,c1) in enumerate(hits):
        for b, q2,c2 in hits[i+1:]:
            if ((key == "budget" and a != b) or (a[0] == b[0] and a[1] != b[1])) and not distinct_context(c1,c2):
                return Conflict(key, title, (q1, q2), f"Confirm the final {title.lower()}.",
                    f"You gave two different {title.lower()} values. Which is the current commitment?",
                    title.lower(), key, words)
    return None

def _constraint_conflicts(text: str) -> list[Conflict]:
    found=[]
    items=extract_constraints(text)
    for index,a in enumerate(items):
        ca=_context_at(text,a.start,a.end)
        for b in items[index+1:]:
            cb=_context_at(text,b.start,b.end)
            if a.metric not in {"budget","latency","delivery_duration","page_count","user_count","throughput"}: continue
            if distinct_context(ca,cb) or ca==cb or a.metric==b.metric=="page_count": continue
            if any(OPTIONAL.search(c.lower()) or re.search(r"\b(?:revised|updated|previously|instead)\b",c,re.I) for c in (ca,cb)): continue
            if incompatible(a,b):
                k=a.metric
                key={"budget":"budget","latency":"performance","delivery_duration":"deadline","page_count":"pages","user_count":"scale","throughput":"performance"}.get(k,k)
                title=k.replace("_"," ").title()
                words={"budget":("budget",),"latency":("latency","response time","load time"),"delivery_duration":("delivery","deadline"),"user_count":("users",),"throughput":("requests",)}.get(k,(k,))
                found.append(Conflict(key,title,(ca,cb),f"Confirm compatible {title.lower()} constraints.",
                    f"The stated {title.lower()} limits cannot both be met. Which limit is intended?",
                    title.lower(),key,words))
                break
    return found

def detect_conflicts(text: str) -> list[Conflict]:
    """High-precision contradictions in `text`, in a stable order."""
    found = [_pages_conflict(text), _login_conflict(text), _platform_conflict(text),
             _exact_conflict(text, _BUDGET, "budget", "Budget", ("budget",)),
             *additional_rules(text)]
    unique={c.key:c for c in found if c is not None}
    for c in _constraint_conflicts(text): unique.setdefault(c.key,c)
    return list(unique.values())

# Additional rules operate on bounded source slices so both sides remain auditable.

_SPLIT = re.compile(r"[;!?\n]|\.(?=\s|$)|\b(?:but|however|yet)\b|,\s+(?=(?:add|include|no|without|budget|deadline)\b)",re.I)
_SKIP = re.compile(r"\b(?:previous|formerly|originally|revised|updated|changed|instead|old|used to|possibly|later|optional|unless|pending|if|after approval)\b",re.I)
_ADMIN_NO = re.compile(r"\b(?:no|without)\s+(?:an?\s+)?admin(?:istrator)?(?:\s+(?:dashboard|panel))?(?=\s*(?:$|,|needed\b|required\b|for\b|in\b))",re.I)
_PAY_NO = re.compile(r"\b(?:no|without)\s+(?:online\s+)?payments?(?:\s+(?:integration|gateway|processing))?(?=\s*(?:$|,|needed\b|required\b|for\b|in\b))",re.I)
_FIXED = re.compile(r"\b(?:fixed\s+budget|budget\s+(?:is\s+)?fixed)\b|\bbudget\s*(?:is|of|:|=)?\s*(?:₹|INR|USD|EUR|GBP|[$€£])\s*\d",re.I)
_FLEX = re.compile(r"\b(?:(?:flexible|open) budget|budget (?:is )?(?:flexible|open))\b",re.I)
_WHEN = re.compile(r"\b(?:deadline|delivery date|deliver(?:y)?|due|launch|release date)\s*(?:is|:|=|by|on|in)?\s*(\d{4}-\d{2}-\d{2}|\d{1,2} [a-z]+(?: \d{4})?|[a-z]+ \d{1,2}(?:,? \d{4})?|\d{1,2}/\d{1,2}/\d{4})\b",re.I)
_FEATURES = re.compile(r"\b(login|authentication|registration|signup|search|payments?|checkout|admin (?:dashboard|panel)|dashboard|reports?|analytics|notifications?|chat|booking|catalog|cart|wishlist|export|calendar|blog|contact form|inventory|reviews?|maps?|tracking|uploads?|profiles?)\b",re.I)

def _date(raw):
    exprs = extract_deadlines(raw)
    if exprs and exprs[0].kind == "date" and exprs[0].is_usable:
        if exprs[0].parsed_date is not None:
            return exprs[0].parsed_date
        if exprs[0].month and exprs[0].day:
            from datetime import date
            return date(1900, exprs[0].month, exprs[0].day)
    for fmt in ("%Y-%m-%d","%d/%m/%Y","%d %B %Y","%d %b %Y","%B %d %Y","%b %d %Y","%d %B","%d %b","%B %d","%b %d"):
        try:
            return datetime.strptime(raw.replace(",","").title(),fmt).date()
        except ValueError:
            continue
    return None

def _compatible(a,b):
    if distinct_context(a,b): return False
    stage=r"\b(?:prototype|beta|draft|final|launch|milestone|design|testing|phase \w+)\b"
    tags=lambda s:set(re.findall(stage,s.lower()))
    return tags(a)==tags(b)

def additional_rules(text):
    parts=[s.strip(" ,") for s in _SPLIT.split(text) if 0<len(s.strip(" ,"))<=600]
    firm=[s for s in parts if not _SKIP.search(s) and not HEDGE.search(s.lower())]
    positive=[s for s in firm if not NEG.search(s.lower()) and not re.search(r"\b(?:remove|drop|might|could|or)\b",s,re.I)]
    for key,title,negative,affirmative,words,question in [
        ("admin","Admin access",_ADMIN_NO,re.compile(r"\badmin (?:dashboard|panel)\b",re.I),("admin dashboard","admin panel","admin access","no admin","without admin"),"Should the product include an admin dashboard or remain without admin access?"),
        ("payment","Payment scope",_PAY_NO,re.compile(r"\b(?:payments? integration|checkout)\b",re.I),("payment","checkout"),"Should payment integration or checkout be included or excluded?"),
        ("budget","Budget",_FIXED,_FLEX,("budget",),"Is the budget fixed or open to negotiation?"),
    ]:
        pair=next(((a,b) for a in (positive if key=="budget" else firm) if negative.search(a)
                   for b in positive if a!=b and affirmative.search(b) and _compatible(a,b)),None)
        if pair:
            yield Conflict(key,title,pair,question,question,title.lower(),{"budget":"budget","payment":"payments","admin":"admin_management"}[key],words)
    dates=[]
    for s in positive:
        for e in extract_deadlines(s):
            if e.is_usable and e.is_delivery and not e.is_tentative and not e.is_unrelated:
                if e.kind == "date":
                    d = e.parsed_date if e.parsed_date is not None else (datetime(1900, e.month, e.day).date() if (e.month and e.day) else None)
                    if d is not None:
                        dates.append((s, ("date", d, d.year == 1900)))
                elif e.kind == "duration" and e.duration_days is not None:
                    dates.append((s, ("duration_days", e.duration_days, False)))
                elif e.kind == "duration" and e.duration_months is not None:
                    dates.append((s, ("duration_months", e.duration_months, False)))
    for i,(a,(ka,va,noy_a)) in enumerate(dates):
        for b,(kb,vb,noy_b) in dates[i+1:]:
            if ka == kb and va != vb and noy_a == noy_b and _compatible(a,b) and a != b:
                yield Conflict("deadline","Deadline",(a,b),"Two conflicting delivery dates or durations were given for the same milestone.","Which delivery date or duration should we use?","the delivery date","deadline",("deadline","deliver","due","launch","release date"))
                return

def scope_warning(text):
    for part in re.split(r"[;!?\n]|\.(?=\s|$)",text):
        label=re.search(r"\b(?:simple|basic|minimal)\b",part,re.I)
        if not label or NEG.search(part.lower()) or _SKIP.search(part) or HEDGE.search(part.lower()): continue
        features=list(_FEATURES.finditer(part,label.end()))
        names={m[0].lower().rstrip("s").replace("authentication","login").replace("admin panel","admin dashboard").replace("signup","registration") for m in features}
        if len(names)>=5:
            listing=part[features[0].start():features[-1].end()]
            if len(listing)<=600:return (label[0],listing)
    return None
