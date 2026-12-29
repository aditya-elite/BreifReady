"""Evidence verification and UTF-16 offset engine.

Three structures are kept per request:

* ``original``   - the exact string the browser submitted. Never modified.
* ``normalised`` - a comparison-only copy: typographic quotes/dashes straightened, NFKC
                   folded, case folded, invisible format characters dropped, and every
                   whitespace run (\\r\\n, tabs, NBSP, ...) collapsed to one ASCII space.
* ``idx_map``    - for every character of ``normalised``, the code-point index in
                   ``original`` it came from (whitespace run -> first whitespace char;
                   multi-char fold -> every output char points at its source char).

A match found in ``normalised`` is mapped back through ``idx_map`` to a code-point slice of
``original``, widened to whole grapheme clusters, SELF-CHECKED (re-normalising the slice must
reproduce the quote), and only then converted to UTF-16 code units for JavaScript. If any step
cannot be proven correct the quote is still reported as existing but carries no offsets: an
absent highlight is better than a wrong one.

Known limitation (documented, not hidden): folding is per code point, so a quote and the
original must agree on canonical composition (precomposed vs. decomposed accents). Models
echo the text they are given, so this holds in practice; when it does not, the quote simply
fails the existence check and is demoted for human review, the safe direction.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

try:
    import regex
except ImportError:  # optional conservative fallback; never guess Unicode highlights
    regex = None

from app.schemas.common import (
    DEMOTION_WARNING,
    SEMANTIC_WARNING,
    UNVERIFIED_QUOTES_WARNING,
    RequirementSource,
    SemanticSupport,
    Status,
)
from app.schemas.llm_output import LLMRequirement
from app.schemas.response import BackendEvidence, Evidence, Occurrence, Requirement
from app.services.semantics import adds_only_padding, evaluate_semantic_support
from app.services.structured_evidence import CODE_CONTRADICTORY, CODE_TENTATIVE
from app.services.scope_safety import scope_risk
from app.services.tentative import tentative_only

from app.services.textnorm import (  # noqa: E402,F401  (re-exported for callers and tests)
    normalise,
    normalise_with_map,
    to_utf16,
)

# --------------------------------------------------------------------------------------
# Locating quotes
# --------------------------------------------------------------------------------------


MAX_OCCURRENCES = 20


@dataclass(frozen=True)
class Match:
    exists: bool
    multiple_matches: bool = False
    start_cp: int | None = None
    end_cp: int | None = None
    start16: int | None = None
    end16: int | None = None
    matched_text: str | None = None
    # (start16, end16, text) for every occurrence that passed the self-check (capped); the
    # primary match, when it has a highlight, is the first entry.
    occurrences: tuple[tuple[int, int, str], ...] = ()

    @property
    def has_highlight(self) -> bool:
        return self.start16 is not None


_GRAPHEME = regex.compile(r"\X", regex.V1) if regex else None


class TextIndex:
    """Per-request index over the original text. Build once, locate many quotes."""

    def __init__(self, original: str) -> None:
        self.original = original
        self.normalised, self.idx_map = normalise_with_map(original)
        self._boundaries: list[int] | None = None

    @property
    def boundaries(self) -> list[int]:
        """Sorted code-point offsets where a grapheme cluster starts, plus len(original)."""
        if self._boundaries is None:
            if _GRAPHEME:
                starts = [m.start() for m in _GRAPHEME.finditer(self.original)]
            else:
                # Permit only provably conservative fallback boundaries: start/end,
                # ASCII-to-ASCII (except CRLF), or around ASCII whitespace if not
                # followed by combining/control characters. Other spans get no highlight.
                starts = [0]
                for i in range(1, len(self.original)):
                    prev, cur = self.original[i-1:i+1]
                    if prev == "\r" and cur == "\n":
                        continue
                    if unicodedata.category(cur).startswith("M") or cur in "\u200d\u200c" or 0x1F3FB <= ord(cur) <= 0x1F3FF:
                        continue
                    if (prev.isascii() and cur.isascii()) or (prev in " \t\r\n") or (cur in " \t\r\n" and unicodedata.category(prev) != "Cf" and ord(prev) not in {0x0D4E, 0x111C2, 0x111C3, 0x1193F, 0x11941, 0x11A3A, 0x11A84, 0x11A85, 0x11A86, 0x11A87, 0x11A88, 0x11A89, 0x11D46}):
                        starts.append(i)
            if starts[-1:] != [len(self.original)]:
                starts.append(len(self.original))
            self._boundaries = starts
        return self._boundaries

    def _expand_to_graphemes(self, start: int, end: int) -> tuple[int, int]:
        b = self.boundaries
        s = b[bisect_right(b, start) - 1]
        e = b[bisect_left(b, end)]
        return s, e

    def _span_at(self, pos: int, q: str) -> tuple[int, int] | None:
        """Code-point span in the original for the match of `q` at normalised offset `pos`, widened to
        whole grapheme clusters and SELF-CHECKED. None if it cannot be proven correct."""
        start_cp = self.idx_map[pos]
        end_cp = self.idx_map[pos + len(q) - 1] + 1
        # Never split a grapheme cluster (combining marks, ZWJ emoji, variation selectors).
        start_cp, end_cp = self._expand_to_graphemes(start_cp, end_cp)
        # Mapping self-check: the highlighted slice must normalise back to the quote.
        if normalise(self.original[start_cp:end_cp]).strip() != q:
            return None
        return start_cp, end_cp

    def locate(self, quote: str) -> Match:
        q = normalise(quote).strip()
        if not q:
            return Match(exists=False)
        first = self.normalised.find(q)
        if first == -1:
            return Match(exists=False)

        # Every occurrence (overlapping ones count), each one independently proven.
        positions = [first]
        nxt = self.normalised.find(q, first + 1)
        while nxt != -1 and len(positions) < MAX_OCCURRENCES * 4:
            positions.append(nxt)
            nxt = self.normalised.find(q, nxt + 1)
        multiple = len(positions) > 1

        occurrences: list[tuple[int, int, str]] = []
        seen: set[tuple[int, int]] = set()
        primary: tuple[int, int] | None = None
        for i, pos in enumerate(positions):
            span = self._span_at(pos, q)
            if i == 0:
                primary = span
            if span is None or span in seen or len(occurrences) >= MAX_OCCURRENCES:
                continue
            seen.add(span)
            s16, e16 = to_utf16(self.original, *span)
            occurrences.append((s16, e16, self.original[span[0] : span[1]]))

        if primary is None:
            # First match cannot be highlighted safely: still verified, no primary offsets.
            return Match(exists=True, multiple_matches=multiple, occurrences=tuple(occurrences))
        start_cp, end_cp = primary
        start16, end16 = to_utf16(self.original, start_cp, end_cp)
        return Match(
            exists=True,
            multiple_matches=multiple,
            start_cp=start_cp,
            end_cp=end_cp,
            start16=start16,
            end16=end16,
            matched_text=self.original[start_cp:end_cp],
            occurrences=tuple(occurrences),
        )


def locate(original: str, quote: str) -> Match:
    """Convenience wrapper: locate ``quote`` in ``original``."""
    return TextIndex(original).locate(quote)


def build_backend_evidence(match: Match) -> BackendEvidence:
    """Create the `backend` object. Only ever built here, never taken from LLM output."""
    if not match.exists:
        return BackendEvidence(verified=False)
    occurrences = [Occurrence(start=s, end=e, matched_text=t) for s, e, t in match.occurrences]
    if not match.has_highlight:
        return BackendEvidence(verified=True, multiple_matches=match.multiple_matches, occurrences=occurrences)
    return BackendEvidence(
        verified=True,
        unit="utf16",
        start=match.start16,
        end=match.end16,
        matched_text=match.matched_text,
        multiple_matches=match.multiple_matches,
        occurrences=occurrences,
    )


# --------------------------------------------------------------------------------------
# Verification, enforcement and demotion
# --------------------------------------------------------------------------------------

_DEFAULT_DEMOTED_CLARIFICATION = (
    "The supporting quote could not be verified in the request; confirm this with the client."
)
_DEFAULT_SEMANTIC_CLARIFICATION = "Confirm with the client exactly what they require here."
REASON_CONFIRMED = "Stated explicitly in the request; the quote was found verbatim."
REASON_DEMOTED = "The quote given for this item could not be found in the request, so it is not treated as confirmed."
REASON_SEMANTIC = "The quote exists, but it may not support this requirement, so it needs human review."
REASON_MISSING = "Not stated anywhere in the request."


def _dedupe_quotes(quotes: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for quote in quotes:
        key = normalise(quote).strip()
        if key and key not in seen:
            seen.add(key)
            out.append(quote)
    return out


def _join_warnings(*warnings: str | None) -> str | None:
    parts = [w for w in warnings if w]
    return "; ".join(parts) if parts else None


def gloss(quote: str, title: str = "") -> str:
    """The quote plus English names for the topics, months and currency it states in Hindi, Tamil or a mix.

    Used only to compare a model's English title with the client's words. The stored evidence is never changed.
    """
    from app.services.language import english_gloss

    # A title in the client's own words needs no English counterpart.
    return quote if title and normalise(title).strip() in normalise(quote) else english_gloss(quote, title)


def verify_requirement(
    index: TextIndex,
    item: LLMRequirement,
    *,
    known_checklist_keys: frozenset[str] = frozenset(),
    reference_date: date | None = None,
) -> Requirement:
    """Build the verified response `Requirement` for one raw LLM requirement.

    Three independent layers, in order: (1) schema (already done by LLMOutput), (2) exact quote
    existence, (3) conservative semantic support. Anything that fails (2) or (3) can never be CONFIRMED.
    """
    if item.status == Status.MISSING:
        source = (
            RequirementSource.CHECKLIST
            if item.checklist_key and item.checklist_key in known_checklist_keys
            else RequirementSource.MODEL_SUGGESTED
        )
        return Requirement(
            id=item.id,
            title=item.title,
            description=item.description,
            reason=item.reason or REASON_MISSING,
            status=Status.MISSING,
            evidence=None,
            why_relevant=item.why_relevant,
            source=source,
        )

    quotes = _dedupe_quotes([e.quote for e in (item.evidence or [])])
    evidence = [Evidence(quote=q, backend=build_backend_evidence(index.locate(q))) for q in quotes]
    verified = [e for e in evidence if e.backend.verified]
    failed = [e for e in evidence if not e.backend.verified]
    checks=[{"check":"source_evidence","result":"partial" if verified and failed else "passed" if verified else "failed","reason":f"{len(verified)} of {len(evidence)} submitted quotations matched the source."}]

    # The model's vague_term must itself appear in the request, or it is dropped.
    vague_term = item.vague_term
    vague_warning: str | None = None
    if vague_term and item.status == Status.UNCLEAR and not index.locate(vague_term).exists:
        vague_term = None
        vague_warning = "The flagged vague term was not found in the request and was removed"
    if item.status == Status.CONFIRMED:
        vague_term = None

    if item.status == Status.CONFIRMED:
        if not verified:
            # Demotion rule: a CONFIRMED item with zero verifiable quotes is never allowed
            # into Confirmed Scope.
            return Requirement(
                id=item.id,
                title=item.title,
                description=item.description,
                reason=REASON_DEMOTED,
                status=Status.UNCLEAR,
                evidence=evidence,
                clarification_needed=item.clarification_needed or _DEFAULT_DEMOTED_CLARIFICATION,
                verification_warning=DEMOTION_WARNING,
                demoted=True,
                verification_checks=checks,
            )

        # A model often pads a stated feature with a sentence of its own ("the website must allow users to...").
        # The padding is not evidence, so it is removed; the title still has to pass every check below by itself.
        if item.description:
            texts = [e.quote for e in verified]
            whole = scope_risk(item.title, item.description, texts, index.original) or evaluate_semantic_support(
                item.title, item.description, [gloss(q, item.title) for q in texts], original=index.original, apply_scope=False,
                reference_date=reference_date or date.today()).support == SemanticSupport.WEAK
            if whole and adds_only_padding(item.description, texts):
                item = item.model_copy(update={"description": None})
                checks.append({"check": "description_removed", "result": "passed", "reason": "The proposed description added details that are not in the quote, so it was left out."})

        # Layer 3: does the (existing) quote plausibly support THIS requirement?
        eff_ref = reference_date if reference_date is not None else date.today()
        tentative = tentative_only(index.original, [e.quote for e in verified], item.title)
        risk = "Stated tentatively" if tentative else scope_risk(item.title, item.description, [e.quote for e in verified], index.original)
        checks.append({
            "check": "scope_constraints",
            "result": "failed" if risk else "passed",
            "reason": (
                f"[{CODE_TENTATIVE}] Requirement stated tentatively: {risk}"
                if tentative
                else f"[{CODE_CONTRADICTORY}] {risk}"
                if risk and ("not supported" in risk.lower() or "different" in risk.lower() or "exclusion" in risk.lower() or "does not match" in risk.lower())
                else risk or "No conflict detected by the bounded actor, phase, polarity and numeric rules."
            ),
        })
        decision = None if risk else evaluate_semantic_support(
            item.title,
            item.description,
            [gloss(e.quote, item.title) for e in verified],
            original=index.original,
            apply_scope=False,
            reference_date=eff_ref,
        )
        support = SemanticSupport.WEAK if risk else decision.support
        checks.append({
            "check": "lexical_support",
            "result": "skipped" if risk else "passed" if support == SemanticSupport.SUPPORTED else "failed",
            "reason": (
                "Prior guard failed."
                if risk
                else f"[{decision.code}{f':{decision.category}' if decision.category else ''}] {decision.explanation}"
            ),
        })
        if support == SemanticSupport.WEAK:
            warning = SEMANTIC_WARNING
            if failed:
                warning = _join_warnings(warning, UNVERIFIED_QUOTES_WARNING)
            reason = risk or (decision.explanation if decision and decision.explanation else REASON_SEMANTIC)
            clarification = (
                f"Is {item.title} required for this release?"
                if tentative
                else risk
                or (decision.clarification if decision and decision.clarification else None)
                or item.clarification_needed
                or _DEFAULT_SEMANTIC_CLARIFICATION
            )
            return Requirement(
                id=item.id,
                title=item.title,
                description=item.description,
                reason=reason,
                status=Status.UNCLEAR,
                evidence=evidence,
                clarification_needed=clarification,
                verification_warning=warning,
                semantic_support=SemanticSupport.WEAK,
                verification_checks=checks,
            )

        warning = None
        if failed:
            warning = f"{len(failed)} quote(s) could not be verified in the request and were removed"
        confirmed_reason = item.reason or (
            decision.explanation if decision and decision.explanation else REASON_CONFIRMED
        )
        return Requirement(
            id=item.id,
            title=item.title,
            description=item.description,
            reason=confirmed_reason,
            status=Status.CONFIRMED,
            evidence=verified,
            verification_warning=warning,
            semantic_support=SemanticSupport.SUPPORTED,
            verification_checks=checks,
        )

    # UNCLEAR: keep every quote (including contradictory ones) and flag any that failed.
    warning = UNVERIFIED_QUOTES_WARNING if failed else None
    default_reason = (
        f"\u201c{vague_term}\u201d is too vague to build from."
        if vague_term
        else "The request mentions this but not clearly enough to build from."
    )
    return Requirement(
        id=item.id,
        title=item.title,
        description=item.description,
        reason="Stated tentatively" if tentative_only(index.original,[e.quote for e in verified],item.title) else item.reason or default_reason,
        status=Status.UNCLEAR,
        evidence=evidence,
        vague_term=vague_term,
        clarification_needed=item.clarification_needed,
        verification_warning=_join_warnings(warning, vague_warning),
        is_contradiction=item.is_contradiction and len(evidence) >= 2,
        verification_checks=checks,
    )


def mark_exclusions(original: str, requirements: list[Requirement]) -> list[Requirement]:
    """Flag items whose every verified quote is a plain refusal ("no mobile app", "ब्लॉग नहीं चाहिए").

    The status stays UNCLEAR so a refusal can never enter confirmed scope; the flag only says that the
    client did decide this, so it is not reported as an open question.
    """
    from app.services.language import interpret, is_exclusion

    clauses = None
    out = []
    for req in requirements:
        quotes = [e.quote for e in (req.evidence or []) if e.backend.verified]
        if req.status == Status.UNCLEAR and not req.is_contradiction and not req.demoted and quotes and len(quotes) == len(req.evidence or []):
            clauses = clauses if clauses is not None else interpret(original)
            own = [[c for c in clauses if normalise(q).strip(" .,") in normalise(c["original"])] for q in quotes]
            # A quote that also asks for something ("a website, not an app") is mixed and stays open.
            plain = [interpret(q) for q in quotes]
            if all(o and all(is_exclusion(c) for c in o) for o in own) and all(p and all(is_exclusion(c) for c in p) for p in plain) and not any(
                re.search(r"\b(?:but|except|unless|only|with|if|until|yet)\b|(?<!not )(?<!n't )\b(?:build|create|add)\b", q, re.I) for q in quotes
            ):
                req = req.model_copy(update={
                    "is_exclusion": True,
                    "reason": "The client said this is not wanted. It is recorded as an exclusion, not as an open question.",
                    "clarification_needed": "No question needed unless the client changes their mind.",
                    "verification_warning": None if req.semantic_support != SemanticSupport.WEAK else req.verification_warning,
                })
        out.append(req)
    return out


def verify_requirements(
    original: str,
    items: Sequence[LLMRequirement],
    *,
    known_checklist_keys: frozenset[str] = frozenset(),
    reference_date: date | None = None,
) -> list[Requirement]:
    """Verify every requirement against ``original``. Order and ids are preserved."""
    index = TextIndex(original)
    return [verify_requirement(index, it, known_checklist_keys=known_checklist_keys, reference_date=reference_date) for it in items]
