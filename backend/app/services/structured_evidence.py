"""Typed, deterministic semantic evidence verification across 13 requirement categories.

Runs AFTER exact quote verification and scope/safety checks. It NEVER bypasses exact quotation
matching, NEVER promotes tentative or ambiguous statements, and NEVER accepts an unrelated number,
date, brand, or actor appearing elsewhere in the request.

Every decision returns an explainable ``SemanticDecision`` carrying a stable ``code``:
  - exact_quote_verified
  - structured_value_matched
  - semantic_equivalence
  - tentative_requirement
  - contradictory_evidence
  - invalid_value
  - ambiguous_interpretation
  - unsupported_detail
  - insufficient_support
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from app.schemas.common import SemanticSupport
from app.services.constraints import comparable, extract_constraints
from app.services.deadlines import (
    DeadlineExpr,
    extract_deadlines,
    is_deadline_claim,
    is_weekly_cadence_claim,
)
from app.services.textnorm import normalise

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

# Explainable decision codes.
CODE_EXACT = "exact_quote_verified"
CODE_STRUCTURED = "structured_value_matched"
CODE_EQUIVALENCE = "semantic_equivalence"
CODE_TENTATIVE = "tentative_requirement"
CODE_CONTRADICTORY = "contradictory_evidence"
CODE_INVALID = "invalid_value"
CODE_AMBIGUOUS = "ambiguous_interpretation"
CODE_UNSUPPORTED_DETAIL = "unsupported_detail"
CODE_INSUFFICIENT = "insufficient_support"


@dataclass(frozen=True)
class SemanticDecision:
    support: SemanticSupport
    code: str
    category: str | None = None
    explanation: str = ""
    clarification: str | None = None


# Bounded, multi-word paraphrase normalizations applied identically to claim/evidence.
# Every mapping preserves actor, polarity, phase, modality, quantities, and brands.
_PHRASE_MAPPINGS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    # Authentication
    ("authentication", re.compile(r"\b(?:sign[\s-]+in|log[\s-]+in|signing\s+in|logging\s+in|user\s+accounts?|create\s+(?:an?\s+)?account(?!\s+(?:dashboard|panel|page|screen|settings|overview|menu|section|view|module|portal)\b))\b", re.I), " login "),
    ("authentication", re.compile(r"\b(?:sign[\s-]+up|signing\s+up)\b", re.I), " registration "),
    ("authentication", re.compile(r"\b(?:auth|authentication|authenticated\s+access)\b", re.I), " login "),
    # Light verb in a payment noun phrase, not a blanket synonym for "make".
    # Keep the channel, actor, qualifiers, negation and any brand intact.
    ("payment", re.compile(r"\b(?:make|makes|making)\s+(?P<channel>online\s+)?payments?\b", re.I), r" \g<channel>payment "),
    # Platform compatibility (phones -> mobile compatible, never implies specific OS like iOS/Android)
    ("platform", re.compile(r"\b(?:works?\s+on\s+(?:smart)?phones?|mobile[\s-]+friendly)\b", re.I), " mobile compatible "),
    ("platform", re.compile(r"\b(?:smartphones?|phones?)\b", re.I), " mobile "),
    ("platform", re.compile(r"\b(?:compatibility|compatible|runs?\s+on|works?\s+on)\b", re.I), " compatible "),
    ("platform", re.compile(r"\bapp\s+stores?\b", re.I), " appstore "),
    # Deliverables: "logo" implies logo design deliverable in brief context
    ("deliverable", re.compile(r"\b(?:need|design)\s+a\s+logo\b", re.I), " logo design "),
    # Project types
    ("project_type", re.compile(r"\bonline\s+(?:store|shop)\b", re.I), " ecommerce website "),
    ("project_type", re.compile(r"\be[\s-]?commerce\s+(?:website|site|store|shop)\b", re.I), " ecommerce website "),
    ("project_type", re.compile(r"\blanding\s+page\b", re.I), " website "),
    # Hosting & deployment
    ("hosting", re.compile(r"\b(?:hosted\s+on|deploy(?:ed)?\s+(?:it\s+)?on|runs?\s+on)\b", re.I), " deploy "),
    ("hosting", re.compile(r"\bhosting\b", re.I), " deploy "),
    # Weekly cadence
    ("duration", re.compile(r"\bevery\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I), " weekly "),
    # Language requirements (names remain strictly literal; only wrapper phrase normalizes)
    ("language", re.compile(r"\blanguage\s+support\b", re.I), " language "),
    # Budget / currency phrasing
    ("budget", re.compile(r"\b(?:budget\s+of|budget\s+is|budget\s*:)\b", re.I), " budget "),
)

# First-person speaker pronouns refer to the client submitting the request (NEVER "customer").
_CLIENT_SPEAKER_RE = re.compile(r"\b(?:i|we)\s+(?=(?:will|shall|can|provide|supply|send|share|give|have|own)\b)", re.I)

# Brand / technology / protocol names that must match literally (no cross-brand substitution).
_EXACT_TECH_BRANDS = frozenset(
    """stripe paypal razorpay paytm phonepe gpay shopify woocommerce wordpress wix squarespace magento
    react angular vue svelte nextjs node nodejs django flask fastapi laravel rails spring dotnet
    firebase supabase mongodb mysql postgres postgresql redis aws azure gcp vercel netlify heroku
    docker kubernetes figma flutter swift kotlin whatsapp twilio sendgrid mailchimp salesforce
    graphql oauth sso saml apple applepay google amex visa mastercard upi jwt sms
    android ios iphone ipad facebook github slack zapier hubspot quickbooks linkedin instagram
    hostinger windows linux macos python javascript typescript java golang rust ruby php
    json xml csv graphql rest grpc""".split()
)

# Language names must match literally, never treated as interchangeable synonyms.
_LANGUAGES = frozenset(
    "tamil hindi english telugu malayalam kannada bengali marathi gujarati punjabi urdu "
    "french german spanish italian portuguese arabic japanese chinese korean mandarin russian "
    "sinhala odia assamese nepali".split()
)

_EXCLUSION_RE = re.compile(
    r"\b(?:no|not|never|without|exclude[ds]?|out\s+of\s+scope|do\s+not|don't|does\s+not|doesn't|"
    r"not\s+needed|not\s+required|unnecessary)\b",
    re.I,
)


def _apply_phrase_mappings(text: str, *, is_source: bool = False) -> tuple[str, set[str]]:
    norm = normalise(text)
    matched_categories: set[str] = set()
    if is_source and _CLIENT_SPEAKER_RE.search(norm):
        norm = _CLIENT_SPEAKER_RE.sub("client ", norm)
        matched_categories.add("deliverable")
    for category, pattern, replacement in _PHRASE_MAPPINGS:
        if pattern.search(norm):
            norm = pattern.sub(replacement, norm)
            matched_categories.add(category)
    return norm, matched_categories


def _tokens(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(normalise(text)) if len(t) > 1 or t.isdigit()]


def _check_deadline_evidence(
    claim: str,
    quotes: list[str],
    original: str | None = None,
    *,
    reference_date: date | None = None,
) -> SemanticDecision | None:
    """Typed verifier for deadlines, calendar dates, relative durations, weekdays, and periods.

    Returns a ``SemanticDecision`` when the requirement is a deadline/duration claim (or when a
    submitted deadline quote is invalid, ambiguous, past, tentative, or unrelated).
    Returns ``None`` if the claim is not about deadlines/dates/durations.
    """
    claim_is_deadline = is_deadline_claim(claim)
    if not claim_is_deadline:
        return None

    # Gather deadline expressions from each verified quote, enriched with source clause context
    # when the quote is a short fragment like "by 25/12/2026" or "2026-12-25".
    src_exprs: list[DeadlineExpr] = []
    for q in quotes:
        if original:
            from app.services.textnorm import normalise_with_map
            norm_orig, idx_map = normalise_with_map(original)
            q_norm = normalise(q).strip()
            pos = norm_orig.find(q_norm)
            if pos != -1:
                raw_start = idx_map[pos]
                raw_end = idx_map[pos + len(q_norm) - 1] + 1
                full = extract_deadlines(original, reference_date=reference_date)
                q_exprs = extract_deadlines(q, reference_date=reference_date)
                for qe in q_exprs:
                    # Prefer matching expression from full source to preserve surrounding context.
                    matched_full = next(
                        (
                            fe for fe in full
                            if normalise(fe.raw) == normalise(qe.raw)
                            and fe.start >= max(0, raw_start - 4)
                            and fe.end <= raw_end + 4
                        ),
                        None,
                    )
                    src_exprs.append(matched_full or qe)
                continue
        src_exprs.extend(extract_deadlines(q, reference_date=reference_date))

    # Weekly cadence claim ("Weekly email summary" backed by "every Monday").
    if is_weekly_cadence_claim(claim):
        cadence = [e for e in src_exprs if e.kind == "cadence" and not e.is_unrelated]
        if cadence:
            if any(e.is_tentative for e in cadence):
                return SemanticDecision(
                    SemanticSupport.WEAK,
                    CODE_TENTATIVE,
                    "duration",
                    f"Recurring schedule '{cadence[0].raw}' is stated tentatively.",
                    f"Is the schedule '{cadence[0].raw}' confirmed or tentative?",
                )
            return SemanticDecision(
                SemanticSupport.SUPPORTED,
                CODE_EQUIVALENCE,
                "duration",
                f"Recurring weekly schedule matched '{cadence[0].raw}'.",
            )

    if not src_exprs:
        return None  # Let lexical/other matchers handle non-date wording like "Complete it ASAP".

    # 1. Invalid calendar dates (e.g. 32/12/2026, 29/02/2025).
    bad = [e for e in src_exprs if e.status == "invalid"]
    if bad:
        b = bad[0]
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INVALID,
            "deadline",
            b.reason,
            f"The date '{b.raw}' is not a valid calendar date. What is the intended delivery date?",
        )

    # 2. Ambiguous numeric date format (e.g. 05/06/2026).
    amb_fmt = [e for e in src_exprs if e.status == "ambiguous_format"]
    if amb_fmt:
        a = amb_fmt[0]
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_AMBIGUOUS,
            "deadline",
            a.reason,
            f"Does '{a.raw}' mean DD/MM/YYYY or MM/DD/YYYY?",
        )

    # 3. Two-digit year (e.g. 25/12/26).
    amb_yr = [e for e in src_exprs if e.status == "ambiguous_year"]
    if amb_yr:
        a = amb_yr[0]
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_AMBIGUOUS,
            "deadline",
            a.reason,
            f"Please confirm the full four-digit year for '{a.raw}'.",
        )

    # 4. Past delivery deadlines (never silently rewrite the year).
    past = [e for e in src_exprs if e.status == "past" and e.is_delivery]
    if past:
        p = past[0]
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INVALID,
            "deadline",
            f"Deadline {p.reason} Confirm the intended year without assuming it.",
            f"The date '{p.raw}' is in the past. Please confirm the intended delivery date and year.",
        )

    # 5. Distinguish delivery dates from unrelated dates (meeting, founded, invoice, etc.).
    delivery = [e for e in src_exprs if e.is_usable and e.is_delivery]
    if not delivery:
        unrel = [e for e in src_exprs if e.is_unrelated]
        if unrel:
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_INSUFFICIENT,
                "deadline",
                f"Date '{unrel[0].raw}' appears in a non-delivery context and does not establish a delivery deadline.",
                f"'{unrel[0].raw}' does not appear to be a delivery deadline. What is the expected delivery date?",
            )
        # Bare date with no delivery cue at all.
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_INSUFFICIENT,
            "deadline",
            f"Date '{src_exprs[0].raw}' lacks delivery context to confirm it as a project deadline.",
            f"Is '{src_exprs[0].raw}' the project delivery deadline?",
        )

    # 6. Tentative delivery deadlines cannot be confirmed.
    if all(e.is_tentative for e in delivery):
        t = delivery[0]
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_TENTATIVE,
            "deadline",
            f"Deadline '{t.raw}' is stated tentatively.",
            f"Is '{t.raw}' a firm delivery deadline or only a tentative target?",
        )

    # 7. Check any explicit deadline value asserted in the claim against the verified evidence.
    claim_exprs = extract_deadlines(claim, reference_date=reference_date)
    claim_keys = [ce for ce in claim_exprs if ce.canonical_key() is not None]
    delivery_keys = {e.canonical_key() for e in delivery if e.canonical_key() is not None}

    if claim_keys:
        for ce in claim_keys:
            ck = ce.canonical_key()
            if ck not in delivery_keys:
                # Never invent a year or an absolute date from a relative expression.
                if ce.kind == "date" and ce.year_specified and any(e.kind != "date" or not e.year_specified for e in delivery):
                    return SemanticDecision(
                        SemanticSupport.WEAK,
                        CODE_UNSUPPORTED_DETAIL,
                        "deadline",
                        f"Claim asserts an exact calendar date '{ce.raw}' that is not stated in the source expression '{delivery[0].raw}'.",
                        f"Please confirm the exact delivery date (including year) instead of assuming '{ce.raw}'.",
                    )
                if ce.status in ("invalid", "ambiguous_format", "ambiguous_year"):
                    return SemanticDecision(
                        SemanticSupport.WEAK,
                        CODE_INVALID if ce.status == "invalid" else CODE_AMBIGUOUS,
                        "deadline",
                        ce.reason,
                        f"Please clarify the intended date for '{ce.raw}'.",
                    )
                return SemanticDecision(
                    SemanticSupport.WEAK,
                    CODE_UNSUPPORTED_DETAIL,
                    "deadline",
                    f"Claim value '{ce.raw}' does not match the verified deadline evidence '{delivery[0].raw}'.",
                    f"Please confirm whether the delivery deadline is '{delivery[0].raw}' or '{ce.raw}'.",
                )

    matched = delivery[0]
    cat = "duration" if matched.kind in ("duration", "relative_period") else "deadline"
    return SemanticDecision(
        SemanticSupport.SUPPORTED,
        CODE_STRUCTURED,
        cat,
        f"Structured {cat} matched '{matched.raw}' ({matched.reason.rstrip('.')}).",
    )


def _check_budget_or_quantity(claim: str, quotes: list[str], original: str | None = None) -> SemanticDecision | None:
    """When both claim and evidence contain a parsed quantitative constraint (budget, latency,
    throughput, storage, upload size, page/user count) and the constraints match exactly."""
    claim_c = extract_constraints(claim)
    if not claim_c:
        return None
    evidence = " ".join(quotes)
    ev_c = extract_constraints(evidence)
    if not ev_c:
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_UNSUPPORTED_DETAIL,
            "quantity",
            f"Claim asserts numeric constraint '{claim_c[0].source}' with no matching structured value in the quote.",
            f"Can you confirm the exact value '{claim_c[0].source}'?",
        )

    # Check non-budget money guard if original context is available.
    allow_generic_money = True
    if original:
        for sc in ev_c:
            if sc.metric == "money":
                pos = original.find(quotes[0])
                if pos != -1:
                    pre = original[max(0, pos - 40):pos]
                    if re.search(r"\b(?:fee|shipping|tax|gst|vat|discount|refund|salary|revenue|penalty|fine|deposit|commission)\b", pre, re.I):
                        allow_generic_money = False
                        break

    matched_metrics: set[str] = set()
    for a in claim_c:
        if a.comparator in ("approx", "range_review"):
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_AMBIGUOUS,
                "quantity",
                f"Numeric value '{a.source}' is a range or estimate requiring explicit confirmation.",
                f"What exact single value should replace '{a.source}'?",
            )
        hit = next(
            (
                b for b in ev_c
                if comparable(a, b, allow_generic_money=allow_generic_money)
                and a.canonical_value == b.canonical_value
                and a.comparator == b.comparator
            ),
            None,
        )
        if hit is None:
            return SemanticDecision(
                SemanticSupport.WEAK,
                CODE_UNSUPPORTED_DETAIL,
                "quantity",
                f"Numeric constraint '{a.source}' does not match source value, unit, currency, or comparator.",
                f"Confirm the exact value, unit, and comparator (source says '{ev_c[0].source}').",
            )
        matched_metrics.add("budget" if a.metric in ("budget", "money") else ("performance" if a.metric in ("latency", "throughput") else "quantity"))

    # Make sure no unsupported brand/language/extra tech sneaks through on the same claim.
    c_brands = _EXACT_TECH_BRANDS & set(_tokens(claim))
    e_brands = _EXACT_TECH_BRANDS & set(_tokens(evidence))
    if not c_brands <= e_brands:
        missing = sorted(c_brands - e_brands)
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_UNSUPPORTED_DETAIL,
            "technology",
            f"Claim mentions unstated technology/brand: {', '.join(missing)}.",
            f"Was {', '.join(missing)} explicitly requested, or is it optional?",
        )

    cat = next(iter(sorted(matched_metrics)))
    return SemanticDecision(
        SemanticSupport.SUPPORTED,
        CODE_STRUCTURED,
        cat,
        f"Structured {cat} matched ({claim_c[0].source} = {ev_c[0].source}).",
    )


def _check_matching_exclusion(claim: str, quotes: list[str]) -> SemanticDecision | None:
    """Confirm an explicit exclusion requirement ONLY when both claim and evidence explicitly
    negate the same feature (e.g., 'No online payments' backed by 'No online payments')."""
    if not _EXCLUSION_RE.search(normalise(claim)):
        return None
    evidence = " ".join(quotes)
    if not _EXCLUSION_RE.search(normalise(evidence)):
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_CONTRADICTORY,
            "exclusion",
            "Claim states an exclusion without negative evidence in the quote.",
            "Should this item be explicitly excluded from scope?",
        )
    # Strip negation markers and compare remaining feature words strictly.
    strip_words = set("no not never without exclude excluded excludes out of scope do dont does doesnt needed required unnecessary the a an and or is are be".split())
    c_feats = {t for t in _tokens(_EXCLUSION_RE.sub(" ", claim)) if t not in strip_words}
    e_feats = {t for t in _tokens(_EXCLUSION_RE.sub(" ", evidence)) if t not in strip_words}
    # Handle singular/plural light matching (payment/payments, login/logins)
    c_stems = {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in c_feats}
    e_stems = {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in e_feats}
    if c_stems and c_stems <= e_stems:
        return SemanticDecision(
            SemanticSupport.SUPPORTED,
            CODE_STRUCTURED,
            "exclusion",
            f"Explicit exclusion matches source evidence ('{evidence}').",
        )
    return SemanticDecision(
        SemanticSupport.WEAK,
        CODE_INSUFFICIENT,
        "exclusion",
        f"Exclusion wording does not cleanly match the excluded feature in '{evidence}'.",
        f"Confirm which exact feature should be excluded based on '{evidence}'.",
    )


def evaluate_structured_evidence(
    title: str,
    description: str | None,
    quotes: list[str],
    original: str | None = None,
    *,
    reference_date: date | None = None,
) -> SemanticDecision | None:
    """Evaluate typed evidence matchers. Returns None if no typed matcher is decisive,
    so the caller falls back to the conservative lexical/synonym verifier."""
    claim = f"{title} {description or ''}".strip()
    evidence = " ".join(quotes)

    # Literal language & brand guards run FIRST — never bypass.
    c_langs = _LANGUAGES & set(_tokens(claim))
    e_langs = _LANGUAGES & set(_tokens(evidence))
    if not c_langs <= e_langs:
        missing = sorted(c_langs - e_langs)
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_UNSUPPORTED_DETAIL,
            "language",
            f"Language(s) not present in source quote: {', '.join(missing)}.",
            f"Confirm whether support for {', '.join(missing)} is actually required.",
        )

    c_brands = _EXACT_TECH_BRANDS & set(_tokens(claim))
    e_brands = _EXACT_TECH_BRANDS & set(_tokens(evidence))
    if not c_brands <= e_brands:
        missing = sorted(c_brands - e_brands)
        return SemanticDecision(
            SemanticSupport.WEAK,
            CODE_UNSUPPORTED_DETAIL,
            "technology",
            f"Technology/brand not present in source quote: {', '.join(missing)}.",
            f"Was {', '.join(missing)} explicitly requested by the client?",
        )

    # Explicit exclusion matching (both sides negative on the exact same feature).
    if _EXCLUSION_RE.search(normalise(claim)):
        return _check_matching_exclusion(claim, quotes)

    # Explicit language support: when the claim explicitly names language(s) and all of them
    # appear literally in the quote, wrapper words like "language support" are redundant.
    if c_langs and c_langs <= e_langs:
        allowed_lang_words = _LANGUAGES | {"language", "languages", "support", "supports", "supporting", "must", "should", "need", "needs", "require", "requires", "provide", "in", "for", "and", "or", "the", "a", "an", "with", "multilingual", "website", "site", "app", "portal", "system"}
        extra_lang_words = set(_tokens(claim)) - allowed_lang_words - set(_tokens(evidence))
        if not extra_lang_words:
            return SemanticDecision(
                SemanticSupport.SUPPORTED,
                CODE_STRUCTURED,
                "language",
                f"Language requirement verified literally ({', '.join(sorted(c_langs))}).",
            )

    # Intelligent deadlines, dates, durations, weekdays, periods, weekly cadence.
    deadline_decision = _check_deadline_evidence(claim, quotes, original, reference_date=reference_date)
    if deadline_decision is not None:
        return deadline_decision

    # Budgets, currencies, performance targets, storage, upload size, numeric quantities.
    # Only decisive when claim contains a structured quantity AND there are no extra unverified
    # topic words that would mask an invented claim (e.g. "Budget of $1500 with free hosting").
    qty_decision = _check_budget_or_quantity(claim, quotes, original)
    if qty_decision is not None:
        if qty_decision.support == SemanticSupport.WEAK:
            return qty_decision
        # Verify the non-numeric topic isn't smuggling an extra feature ("5 pages and mobile app").
        extra_claim_words = set(_tokens(re.sub(r"\d[\d,.]*(?:k|m)?", " ", claim)))
        # Keep only narrow label words allowed around a structured value.
        allowed_labels = frozenset(
            "budget of is cost price amount total maximum minimum at most least less than under below over above "
            "not exceed cannot upload size storage capacity disk latency response time load timeout throughput "
            "must be within in for the a an to handle support page pages user users requests per second sec secs "
            "ms msec milliseconds bytes kb mb gb kib mib gib inr usd eur gbp rupees dollar euro pound delivery "
            "deadline website site app portal api backend system project".split()
        )
        ev_words = set(_tokens(evidence))
        extra_non_label = extra_claim_words - allowed_labels - ev_words
        if not extra_non_label:
            return qty_decision

    return None


def normalise_for_semantic_match(claim: str, evidence: str) -> tuple[str, str, set[str]]:
    """Apply bounded, context-preserving phrase mappings to claim and evidence.
    Returns (mapped_claim, mapped_evidence, matched_categories)."""
    mc, cc = _apply_phrase_mappings(claim, is_source=False)
    me, ce = _apply_phrase_mappings(evidence, is_source=True)
    return mc, me, cc | ce
