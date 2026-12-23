"""Conservative semantic-support check: does a (verified) quote plausibly support a requirement?

Three different questions are kept strictly apart:
  1. Structural validity  - Pydantic schemas.
  2. Quote existence      - verifier.py (exact, normalised text match).
  3. Semantic support     - THIS module.

Finding a quote in the text does not prove that it means what the requirement claims. This module
cannot prove meaning either. It is a cheap, deterministic, explainable HEURISTIC that catches the
obvious failures of a model that "grounds" an invented claim on an unrelated real quote:

  * Specifics guard: numbers, number words and well-known product/brand names mentioned by the
    requirement (title/description) must appear in the evidence. "Stripe payments" backed by the
    quote "payment integration" is rejected because the client never said Stripe.
  * Topic overlap: all of the requirement's content words (after light stemming and a small
    synonym table) must appear in the evidence.

If either check fails the requirement is reported as WEAK and the pipeline moves it out of Confirmed
for human review. It never promotes anything, and passing the check is not a guarantee of correctness.
"""
from __future__ import annotations

import re

from app.schemas.common import SemanticSupport
from app.services.textnorm import normalise
from app.services.scope_safety import scope_risk
from app.services.constraints import extract_constraints

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

# Words that carry no topic information on their own.
_STOP = frozenset(
    """a an the and or of for to in on at by with without from as is are be it its this that these those
    we you they i our your their my me us not no yes any all some each per via into onto over under up
    out use used using need needs needed want wants wanted should must can could will would shall may
    please like also etc new
    feature features functionality functionalities function support system module modules requirement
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
_LANGUAGES = frozenset("tamil hindi english telugu malayalam kannada bengali marathi gujarati punjabi urdu french german spanish italian portuguese arabic japanese chinese korean mandarin russian sinhala odia assamese nepali".split())
def _semantic_text(text: str) -> str:
    # Numeric equivalence is already checked by scope_risk. Canonicalizing both
    # sides avoids rejecting 1000 ms solely because the quote said one second.
    for c in reversed(extract_constraints(text)):
        normalized = f" quantity_{c.metric}_{c.comparator}_{c.canonical_value.normalize()}_{c.canonical_unit} "
        text=text[:c.start]+normalized+text[c.end:]
    return text

def check_semantic_support(title: str, description: str | None, quotes: list[str], *, apply_scope: bool = True) -> SemanticSupport:
    """Return SUPPORTED or WEAK for a requirement given its verified evidence quotes."""
    if not quotes or (apply_scope and scope_risk(title, description, quotes)):
        return SemanticSupport.WEAK
    raw_claim=f"{title} {description or ''}"
    raw_evidence=" ".join(quotes)
    if not (_LANGUAGES & set(_tokens(raw_claim))) <= set(_tokens(raw_evidence)):
        return SemanticSupport.WEAK
    claim_tokens = _tokens(_semantic_text(raw_claim))
    evidence_tokens_list = _tokens(_semantic_text(raw_evidence))
    evidence_tokens = set(evidence_tokens_list)

    # Separate explicit conjuncts that happen to share a synonym cluster.
    # "Reports and analytics" is not fulfilled by a report quote alone.
    if re.search(r"\band\b", normalise(raw_claim)):
        terms = {}
        for token in claim_tokens:
            if token not in _STOP:
                terms.setdefault(_canon(token), set()).add(_stem(token))
        literal_stems = {_stem(token) for token in evidence_tokens}
        if any(len(group)>1 and not group <= literal_stems for group in terms.values()):
            return SemanticSupport.WEAK

    # 1. Specifics guard.
    for specific in _specifics(claim_tokens):
        if not _specific_present(specific, evidence_tokens):
            return SemanticSupport.WEAK

    # 2. Conservative topic coverage including the description; paraphrases may require review.
    title_tokens = [t for t in claim_tokens if t not in _STOP and not t.isdigit()]
    if not title_tokens:
        return SemanticSupport.WEAK  # nothing to judge; the quote's existence was verified
    evidence_canon = {_canon(t) for t in evidence_tokens_list}
    topic = {_canon(t) for t in title_tokens}
    hits = sum(1 for c in topic if c in evidence_canon)
    return SemanticSupport.SUPPORTED if hits == len(topic) else SemanticSupport.WEAK
