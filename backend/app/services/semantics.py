"""Conservative semantic-support check: does a (verified) quote plausibly support a requirement?

Three different questions are kept strictly apart:
  1. Structural validity  - Pydantic schemas.
  2. Quote existence      - verifier.py (exact, normalised text match).
  3. Semantic support     - THIS module (+ structured_evidence.py + deadlines.py).

Finding a quote in the text does not prove that it means what the requirement claims. This module
cannot prove meaning either. It is a cheap, deterministic, explainable verifier that combines:

  * Typed structured evidence matching (deadlines, durations, budgets, currencies, quantities,
    performance targets, technology/brands, languages, explicit exclusions).
  * Bounded context-preserving phrase mappings (authentication, platform compatibility,
    deliverables, project types, hosting/deployment, weekly cadence).
  * Specifics guard: numbers, number words and well-known product/brand names mentioned by the
    requirement must appear in the evidence.
  * Conservative topic coverage: every content concept in the requirement must be grounded.

If any check fails the requirement is reported as WEAK and the pipeline moves it out of Confirmed
for human review with an explicit explanation and targeted clarification question.
"""
from __future__ import annotations

import re
from datetime import date

from app.schemas.common import SemanticSupport
from app.services.constraints import extract_constraints
from app.services.scope_safety import NEG, OPTIONAL, scope_risk
from app.services.structured_evidence import (
    CODE_EQUIVALENCE,
    CODE_EXACT,
    CODE_INSUFFICIENT,
    CODE_UNSUPPORTED_DETAIL,
    SemanticDecision,
    evaluate_structured_evidence,
    normalise_for_semantic_match,
)
from app.services.textnorm import normalise

# Vowel signs are part of a Tamil or Hindi word, so they must not split it.
_WORD_RE = re.compile(r"(?:[^\W_]|[\u0900-\u0963\u0966-\u097F\u0B80-\u0BFF])+", re.UNICODE)

# Words that carry no topic information on their own.
_STOP = frozenset(
    """a an the and or of for to in on at by with without from as is are be it its this that these those
    we you they i our your their my me us not no yes any all some each per via into onto over under up
    out use used using need needs needed want wants wanted should must can could will would shall may
    please like also etc new
    feature features integration integrations functionality functionalities function support system module modules requirement
    requirements capability capabilities option options ability build builds create creates include
    includes provide provides development develop developed implementation implement setup set
    basic simple full complete overall general project work site""".split()
)
# "site" is also a synonym of website; it is stop-listed only as a lone topic word below.
_SYNONYM_GROUPS = [
    {"website", "web", "webpage", "site", "websites", "landing", "portal"},
    {"commerce", "ecommerce", "shop", "store", "shopping", "retail"}, {"cart"}, {"marketplace"}, {"checkout"},
    {"login", "signin", "auth", "authentication"}, {"register", "registration", "signup"}, {"account", "accounts"}, {"password", "passwords"},
    {"admin", "administrator"}, {"dashboard", "panel", "backoffice"}, {"cms"},
    {"payment", "pay", "payments", "gateway", "billing", "checkout", "card", "upi"},
    {"app", "application"}, {"mobile"}, {"android"}, {"ios", "iphone"},
    {"api", "endpoint", "endpoints", "rest", "backend", "service"},
    {"design", "ui", "ux", "layout", "style", "look", "visual", "theme"},
    {"deadline", "deliver", "delivery", "due", "asap", "urgent", "date", "timeline", "schedule", "launch"},
    {"host", "hosting", "domain", "deploy", "deployment", "server"},
    {"language", "multilingual", "translation", "translate"},
    {"seo", "search", "google", "ranking"},
    {"blog", "article", "post", "news"},
    {"contact", "form", "enquiry", "inquiry"},
    {"notification", "notifications", "push", "alert", "alerts", "reminder"},
    {"product", "products", "catalogue", "catalog", "item", "items", "inventory"},
    {"page", "pages", "screen", "screens", "section", "sections"},
    {"user", "users", "customer", "customers", "client", "member", "members"},
    {"report", "reports", "analytics", "statistics", "stats"},
]
_CANON: dict[str, str] = {}
for _i, _group in enumerate(_SYNONYM_GROUPS):
    for _w in _group:
        _CANON.setdefault(_w, f"g{_i}")

_NUMBER_WORDS = frozenset(
    "one two three four five six seven eight nine ten eleven twelve fifteen twenty thirty fifty hundred thousand".split()
)
_BRANDS = frozenset(
    """stripe paypal razorpay paytm phonepe gpay shopify woocommerce wordpress wix squarespace magento
    react angular vue svelte nextjs node nodejs django flask fastapi laravel rails spring dotnet
    firebase supabase mongodb mysql postgres postgresql redis aws azure gcp vercel netlify heroku
    docker kubernetes figma flutter swift kotlin whatsapp twilio sendgrid mailchimp salesforce
    stripe graphql oauth sso saml apple applepay google amex visa mastercard upi jwt sms
    android ios iphone facebook github slack zapier hubspot quickbooks linkedin instagram""".split()
)


def _stem(w: str) -> str:
    if w.endswith("ies") and len(w) > 5:
        return w[:-3] + "y"
    if w.endswith("es") and not w.endswith(("ches", "shes", "sses", "xes", "zzes")) and len(w) > 4:
        return w[:-1]
    for suffix in ("ing", "ed", "es", "s"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            return w[: -len(suffix)]
    return w


def _tokens(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(normalise(text)) if len(t) > 1 or t.isdigit()]


def _canon(token: str) -> str:
    return _CANON.get(token) or _CANON.get(_stem(token)) or _stem(token)


def _specifics(tokens: list[str]) -> set[str]:
    out = set()
    for t in tokens:
        if t.isdigit() or t in _NUMBER_WORDS or t in _BRANDS:
            out.add(t)
    return out


_DIGIT_WORDS = {
    "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
    "8": "eight", "9": "nine", "10": "ten",
}


def _specific_present(token: str, evidence_tokens: set[str]) -> bool:
    if token in evidence_tokens:
        return True
    # "5" and "five" are the same specific.
    other = _DIGIT_WORDS.get(token) or next((d for d, w in _DIGIT_WORDS.items() if w == token), None)
    return other is not None and other in evidence_tokens


# Language names must match literally, not as interchangeable synonyms.
_LANGUAGES = frozenset(
    "tamil hindi english telugu malayalam kannada bengali marathi gujarati punjabi urdu "
    "french german spanish italian portuguese arabic japanese chinese korean mandarin russian "
    "sinhala odia assamese nepali".split()
)


# Words that pick one particular kind of a feature. Adding one is a new claim, never padding.
_QUALIFIERS = re.compile(
    r"\b(?:crypto\w*|bitcoin|blockchain|biometric\w*|fingerprint|fac(?:e|ial) (?:id|recognition)|otp|one[ -]time|two[ -]factor|2fa|social|guest|"
    r"instal?lments?|subscription\w*|recurring|refunds?|cash|real[ -]?time|live|offline|automatic\w*|ai|native|multi\w*|international|free|unlimited|admin\w*|staff|manager\w*|encrypt\w*)\b"
)


def adds_only_padding(description: str, quotes: list[str]) -> bool:
    """True when a model's description brings nothing that could change meaning: no new figure, product, language, refusal or option.

    Such a description can be dropped without hiding a disagreement between the item and its quote.
    """
    text = normalise(description)
    # "Cryptocurrency payments" names the item again in other words; only a full sentence is an explanation of it.
    if not re.search(r"\b(?:must|should|shall|can|will|may|needs?|wants?|requires?|has|have|is|are|allows?|includes?|provides?|supports?|enables?|lets?)\b", text):
        return False
    if _QUALIFIERS.search(text) and not _QUALIFIERS.search(normalise(" ".join(quotes))):
        return False
    tokens, known = _tokens(description), set(_tokens(" ".join(quotes)))
    # "one" and similar words in ordinary prose still count: a wrong quantity is worse than an extra review.
    if any(not _specific_present(t, known) for t in _specifics(tokens)) or not (_LANGUAGES & set(tokens)) <= known:
        return False
    return not (NEG.search(text) or OPTIONAL.search(text) or re.search(r"\bonly\b", text))


def _semantic_text(text: str) -> str:
    # Numeric equivalence is already checked by scope_risk. Canonicalizing both
    # sides avoids rejecting 1000 ms solely because the quote said one second.
    for c in reversed(extract_constraints(text)):
        normalized = f" quantity_{c.metric}_{c.comparator}_{c.canonical_value.normalize()}_{c.canonical_unit} "
        text = text[:c.start] + normalized + text[c.end:]
    return text


def evaluate_semantic_support(
    title: str,
    description: str | None,
    quotes: list[str],
    original: str | None = None,
    *,
    apply_scope: bool = True,
    reference_date: date | None = None,
) -> SemanticDecision:
    """Return a structured, explainable ``SemanticDecision`` for a verified requirement."""
    if not quotes:
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INSUFFICIENT,
            None,
            "No verified source quotation is available.",
            "Provide or confirm the exact client statement for this requirement.",
        )
    if apply_scope:
        risk = scope_risk(title, description, quotes, original)
        if risk:
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_INSUFFICIENT,
                None,
                risk,
                risk,
            )

    raw_claim = f"{title} {description or ''}"
    raw_evidence = " ".join(quotes)

    # 0. Typed structured evidence matchers (deadlines, durations, budgets, quantities,
    #    performance, brands/tech, languages, explicit exclusions).
    structured = evaluate_structured_evidence(
        title, description, quotes, original, reference_date=reference_date
    )
    if structured is not None:
        return structured

    # Literal language guard (also checked inside structured matcher).
    if not (_LANGUAGES & set(_tokens(raw_claim))) <= set(_tokens(raw_evidence)):
        missing = sorted((_LANGUAGES & set(_tokens(raw_claim))) - set(_tokens(raw_evidence)))
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_UNSUPPORTED_DETAIL,
            "language",
            f"Unsupported language(s): {', '.join(missing)}.",
            f"Confirm whether {', '.join(missing)} language support is required.",
        )

    # Apply bounded context-preserving phrase mappings (auth, platform, deliverables, cadence, etc.).
    mapped_claim, mapped_evidence, matched_cats = normalise_for_semantic_match(raw_claim, raw_evidence)
    claim_tokens = _tokens(_semantic_text(mapped_claim))
    evidence_tokens_list = _tokens(_semantic_text(mapped_evidence))
    evidence_tokens = set(evidence_tokens_list)

    # Separate explicit conjuncts that happen to share a synonym cluster.
    # "Reports and analytics" is not fulfilled by a report quote alone.
    if re.search(r"\band\b", normalise(raw_claim)):
        terms: dict[str, set[str]] = {}
        for token in _tokens(_semantic_text(raw_claim)):
            if token not in _STOP:
                terms.setdefault(_canon(token), set()).add(_stem(token))
        literal_stems = {_stem(token) for token in _tokens(_semantic_text(raw_evidence))}
        if any(len(group) > 1 and not group <= literal_stems for group in terms.values()):
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_UNSUPPORTED_DETAIL,
                None,
                "Claim combines distinct terms joined by 'and' that are not all present verbatim in the quote.",
                "Confirm each item listed in this requirement separately with the client.",
            )

    # 1. Specifics guard.
    for specific in _specifics(claim_tokens):
        if not _specific_present(specific, evidence_tokens):
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_UNSUPPORTED_DETAIL,
                None,
                f"Specific value or brand '{specific}' does not appear in the source quote.",
                f"Was '{specific}' explicitly requested by the client?",
            )

    # 2. Conservative topic coverage including the description.
    title_tokens = [t for t in claim_tokens if t not in _STOP and not t.isdigit()]
    if not title_tokens and not (re.search(r"\bsite\b", normalise(title)) and normalise(title).strip() in normalise(raw_evidence)):
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INSUFFICIENT,
            None,
            "Insufficient semantic content in the requirement to verify against the quote.",
            "Clarify the specific requirement with the client.",
        )
    evidence_canon = {_canon(t) for t in evidence_tokens_list}
    topic = {_canon(t) for t in title_tokens}
    missing_topics = [t for t in title_tokens if _canon(t) not in evidence_canon]
    if missing_topics:
        uniq = list(dict.fromkeys(missing_topics))
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INSUFFICIENT,
            None,
            f"Insufficient semantic support: claim terms not grounded in quote ({', '.join(uniq[:5])}).",
            f"Confirm whether {', '.join(uniq[:3])} is explicitly required.",
        )

    if matched_cats:
        cat = sorted(matched_cats)[0]
        return SemanticDecision(
            SemanticSupport.SUPPORTED,
            CODE_EQUIVALENCE,
            cat,
            f"Semantic equivalence recognized ({', '.join(sorted(matched_cats))}).",
        )
    return SemanticDecision(
        SemanticSupport.SUPPORTED,
        CODE_EXACT,
        None,
        "Exact quotation verified and conservative lexical/entity checks passed.",
    )


def check_semantic_support(
    title: str,
    description: str | None,
    quotes: list[str],
    *,
    apply_scope: bool = True,
    original: str | None = None,
    reference_date: date | None = None,
) -> SemanticSupport:
    """Return SUPPORTED or WEAK for a requirement given its verified evidence quotes."""
    return evaluate_semantic_support(
        title,
        description,
        quotes,
        original=original,
        apply_scope=apply_scope,
        reference_date=reference_date,
    ).support
