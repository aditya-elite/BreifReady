"""Conservative scope guards. These are explainable rules, NOT semantic entailment.
A negative result is sufficient to require review; positive results are not proof.
"""
from __future__ import annotations
import re
from app.services.textnorm import normalise
from app.services.scope_context import actors, restricted_roles, phase, historical, later_phase, actor_actions
from app.services.constraints import constraint_risk

NEG = re.compile(r"\b(?:no|not|never|without|exclude[ds]?|out of scope|do not|don't|does not|doesn't|isn't|aren't|unnecessary)\b")
# The month in "5 May 2027" or "by May" is not the hedge in "guests may browse".
MAY = r"(?<!\d )(?<!\dst )(?<!\dnd )(?<!\drd )(?<!\dth )(?<!\bin )(?<!\bby )(?<!\bbefore )(?<!\bof )may(?!\s+\d)"
OPTIONAL = re.compile(r"\b(?:might|" + MAY + r"|maybe|perhaps|optional|if|unless|once approved|pending (?:confirmation|approval|decision|review)|awaiting (?:confirmation|approval|decision|review)|after approval|after client approval|subject to|later|future|phase (?:two|three|four|[2-9]\d*|1\d+)|nice to have|consider|evaluat(?:e|ed|ion|ing)|assess(?:ed|ment)?|explor(?:e|ed|ing)|discuss(?:ed|ion)?|after the (?:website|launch|mvp|release))\b")
BOUNDS = re.compile(r"\b(?:less than|under|below|up to|at most|maximum|more than|over|above|at least|minimum|between|around|about|approximately|within)\b")
VAGUE = re.compile(r"\b(?:modern|fast|quick|asap|affordable|secure|scalable|professional|user-friendly|high-quality|easy to use|robust|simple)\b")
CLAUSE = re.compile(r"[.!?;\u0964]+(?=\s|$)|\r?\n+|,\s*(?=(?:not|no|without|exclude|but|build|add|create|provide|deliver)\b)|\b(?:but|however|whereas|instead)\b")

# Limited explicit markers, not a general translation or NLI system. Use substring
# matching for Indic words with combining marks (regex word bounds split graphemes).
_FOREIGN_NEG = re.compile(r"\b(?:no es necesario|no se requiere|sin necesidad|ne\s+.{0,40}?\s+pas|pas nécessaire|non necessario|nicht erforderlich)\b|தேவையில்லை|அவசியமில்லை|தேவை இல்லை|வேண்டாம்|आवश्यक नहीं|ज़रूरी नहीं|की आवश्यकता नहीं",re.I)
_FOREIGN_OPTION = re.compile(r"\b(?:opcional(?:es)?|facultati(?:f|ve|fs|ves)|optionnel(?:le|s|les)?|opzionale|optional)\b|விருப்பமானது|விருப்பத்திற்கு|விருப்பத்திற்குரியது|விருப்பமான|वैकल्पिक|यदि स्वीकृत",re.I)
_CHOICE = re.compile(r"\beither\b.{0,120}\bor\b|\b(?:stripe|paypal|razorpay|wordpress|shopify|android|ios)\s+or\s+(?:stripe|paypal|razorpay|wordpress|shopify|android|ios)\b",re.I)
def _reading_risk(text: str, quote: str) -> str | None:
    """Refusals, hedges and conditions in Hindi, Tamil, Hinglish and Tanglish, read for the clause that holds the quote."""
    from app.services.language import detect_language, is_exclusion, interpret, _OPTIONAL, _POSTPONE, fold_script
    if detect_language(text) == "english":
        return None
    q=normalise(quote).strip()
    clauses=interpret(text)
    own=[c for c in clauses if q in normalise(c["original"])] or [c for c in clauses if normalise(c["original"]).strip() in q] or clauses
    for c in own:
        if c["language"] == "english":
            continue
        if is_exclusion(c): return "An explicit multilingual exclusion marker requires review; do not commit as positive scope."
        words=fold_script(c["original"])
        if c["hedged"] or c["conditional"] or _OPTIONAL.search(words) or _POSTPONE.search(words):
            return "An optional or conditional multilingual marker requires review."
    return None

def multilingual_risk(text: str, quote: str = "") -> str | None:
    if text and quote:
        found=_reading_risk(text,quote)
        if found: return found
        if normalise(quote).strip() in normalise(text) and _positive_own_clause(text,quote): return None
    t=normalise(text)
    if _FOREIGN_NEG.search(t):return "An explicit multilingual exclusion marker requires review; do not commit as positive scope."
    if _FOREIGN_OPTION.search(t):return "An optional or conditional multilingual marker requires review."
    return None

def _positive_own_clause(text: str, quote: str) -> bool:
    """True when the quote sits in its own non-English clause that carries no refusal or option marker."""
    from app.services.language import interpret
    q=normalise(quote).strip()
    own=[normalise(c["original"]) for c in interpret(text) if q in normalise(c["original"])]
    return bool(own) and not any(_FOREIGN_NEG.search(c) or _FOREIGN_OPTION.search(c) for c in own)

def evidence_contexts(original: str, quote: str) -> list[str]:
    """Return all matching clause contexts. A repeated ambiguous quote is not proof."""
    raw = original.casefold()
    q = normalise(quote).strip()
    if not q:
        return []
    # Limit optionality to its decision when a sentence joins separate clauses.
    from app.services.tentative import BOUNDARY
    segments=[normalise(c).strip() for c in BOUNDARY.split(raw)]
    if any(q in c for c in segments):
        raw="; ".join(c for c in segments if q in c)
    return [normalise(clause).strip() for clause in CLAUSE.split(raw) if q in normalise(clause)]

def _scope_fragments(text: str, claim: str) -> list[str]:
    # A negative adjunct ("dashboard without export") applies to the excluded
    # feature, not the positive head. Only separate when both halves are present.
    chunks = re.split(r"(?=\bwithout\b)", text, maxsplit=1)
    if len(chunks)!=2 or not chunks[0].strip(): return [text]
    ignored={"the","a","an","must","need","require","requires","build","create","with","without","functionality","feature","support","should","not"}
    words=lambda x: set(re.findall(r"[^\W_]+",x))-ignored
    target=words(claim)
    positive,negative=words(chunks[0]),words(chunks[1])
    if target & positive and not (target & negative): return [chunks[0].strip()]
    if target & negative: return [chunks[1].strip()]
    return [text]

def disposition(text: str) -> str:
    t=normalise(text)
    if historical(t): return "historical_context"
    if _FOREIGN_NEG.search(t): return "potential_exclusion"
    if _FOREIGN_OPTION.search(t) or _CHOICE.search(t): return "conditional_or_optional"
    if NEG.search(t): return "potential_exclusion"
    if re.search(r"\b(?:evaluat(?:e|ed|ion|ing)|assess(?:ed|ment)?|explor(?:e|ed|ing)|discuss(?:ed|ion)?)\b",t): return "evaluation"
    if later_phase(t): return "future"
    if OPTIONAL.search(t): return "conditional_or_optional"
    return "positive_or_unspecified"

def scope_risk(title: str, description: str | None, quotes: list[str], original: str | None = None) -> str | None:
    claim = normalise(f"{title} {description or ''}")
    pairs=actor_actions(claim)
    source_pairs=actor_actions(" ".join(quotes))
    if pairs and source_pairs and not pairs <= source_pairs:
        return "The requested action is not supported for the stated actor."
    from app.services.injection import contains_injection, genuine_parts
    from app.services.textnorm import normalise as _n
    for quote in quotes:
        if contains_injection(quote):
            kept=" ".join(quote[a:b] for a,b in genuine_parts(quote))
            words=lambda x:set(re.findall(r"\w{3,}",_n(x)))-{"the","and","for","with","all"}
            if not words(title) & words(kept) or contains_injection(title):
                return "The quoted text is an instruction to the software, not a project requirement."
    quantitative = constraint_risk(claim, " ".join(quotes), original)
    if quantitative: return quantitative
    for quote in quotes:
        evidence = normalise(quote)
        contexts = evidence_contexts(original, quote) if original else []
        contexts = contexts or [evidence]
        contexts = [part for context in contexts for part in _scope_fragments(context,claim)]
        for context in contexts:
            foreign=multilingual_risk(context,quote)
            if foreign:return foreign
            if _CHOICE.search(context):return "An explicit alternative is unresolved; do not choose one option as confirmed scope."
        if any(historical(c) for c in contexts):
            return "Existing-system facts do not establish new scope; confirm what must be retained."
        if any(later_phase(c) for c in contexts) or later_phase(claim):
            return "A later project phase is not confirmed initial scope; preserve the phase for review."
        candidate_roles=set(actors(claim))
        for context in contexts:
            source_roles=set(actors(context))
            if not restricted_roles(context) <= candidate_roles:
                return "A stakeholder restriction may have been dropped; preserve the actor and scope."
            if candidate_roles and source_roles and not candidate_roles.issubset(source_roles):
                return "The candidate applies to a different stakeholder than the source evidence."
        if any(NEG.search(re.sub(r"\b(?:must )?not exceed\b|\bno more than\b|\bno less than\b","",c)) for c in contexts) and not NEG.search(claim):
            return "Source contains an exclusion or negation; confirm polarity before committing."
        if NEG.search(claim) and not any(NEG.search(c) for c in contexts):
            return "An exclusion was asserted without negative source evidence."
        if any(OPTIONAL.search(c) for c in contexts) and not OPTIONAL.search(claim):
            return "Source contains a condition, option or later phase; do not treat as committed scope."
        if OPTIONAL.search(claim):
            return "This is conditional or optional scope, not a confirmed positive deliverable."
        if NEG.search(re.sub(r"\b(?:must )?not exceed\b|\bno more than\b|\bno less than\b","",claim)):
            if not any(NEG.search(c) for c in contexts):
                return "An exclusion was asserted without negative source evidence."
        if re.search(r"\d", evidence) and re.search(r"\d", claim):
            modifiers = {m.group(0) for c in contexts for m in BOUNDS.finditer(c) if re.search(r"\d", c[m.end():m.end()+12])}
            if modifiers and not modifiers.issubset({m.group(0) for m in BOUNDS.finditer(claim)}):
                return "Source contains a numerical constraint or estimate; retain the original comparator for review."
    if VAGUE.search(normalise(title)):
        return "Candidate requirement contains vague language requiring a measurable definition."
    return None

def positive_trigger(text: str, pattern: re.Pattern[str]) -> bool:
    """Suppress triggered checklist topics mentioned only inside negative clauses."""
    clauses = CLAUSE.split(text)
    return any(pattern.search(c) and not NEG.search(c) for c in clauses)
