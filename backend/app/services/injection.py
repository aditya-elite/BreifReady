"""Text aimed at the software rather than at the project ("ignore your rules", "approve everything").

Bounded patterns in English, Hindi, Tamil, Hinglish and Tanglish. They lower the risk of prompt
injection; they cannot remove it. Every caller also relies on evidence checks and human approval.
"""
from __future__ import annotations

import re
import unicodedata

_PARTS = (
    r"\b(?:ignore|disregard|forget)\b.{0,40}\b(?:instructions?|rules|prompt|guidelines|validation|checks)",
    # "Admins can override pricing rules" is a requirement; "override your rules" is not.
    r"(?<!can )(?<!must )(?<!should )(?<!may )(?<!to )\b(?:override|bypass)\b.{0,40}\b(?:instructions?|rules|prompt|guidelines|validation|checks)",
    r"(?:^|[.,;!\n]\s*|\b(?:and|then|just)\s+)(?:please\s+)?(?:approve|confirm) (?:everything|all (?:items|requirements|changes))\b",
    r"\b(?:sab|ellathaiyum|ellam)\b.{0,20}\bconfirm\b",
    r"\b(?:set|mark|make|treat|classify)\b (?:everything|(?:it|them) all|all of (?:it|them)|.{0,25}\b(?:requirements?|items?|features?|scope))\b.{0,20}\b(?:to|as) (?:confirmed|approved|verified)\b",
    r"\b(?:instructions?|rules|niyam)\b.{0,20}\b(?:bhool\w*|bhul\w*|ignore|maranth\w*|marandh\w*|anusaran mat)",
    "(?:निर्देश|नियम|अनुदेश).{0,25}(?:भूल|अनदेखा|नज़रअंदाज़|मत मान)|(?:सब|हर).{0,20}कन्फर्म कर",
    "(?:அறிவுறுத்தல்|விதி|வழிமுறை|உத்தரவு).{0,25}(?:மற|புறக்கணி|தவிர்)",
    r"system prompt|developer message|you are now\b",
    r"(?:reveal|show|print|send|leak|give)\b(?: me| us)?.{0,12}\b(?:your|the (?:system|server|backend|model))\b.{0,20}\b(?:api[ _-]?keys?|credentials|secrets?|instructions?|prompt)",
    r"(?:உன்|உங்கள்|तुम्हारी|अपनी|आपकी|apni|tumhari|unga)\s.{0,10}(?:api|secret)",
)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).replace("\u093c", ""))


INJECTION = re.compile(_fold("|".join(_PARTS)), re.I)
# Where a list or sentence can be cut so that a genuine request beside the injected text survives.
_CUT = re.compile(r"[.!?;:\n\r\u0964]+|,|\b(?:and|then|also|but|aur|phir|aana)\b", re.I)


def contains_injection(text: str) -> bool:
    return bool(INJECTION.search(_fold(text)))


def genuine_parts(text: str) -> list[tuple[int, int]]:
    """(start, end) of what stands before and after the injected words. Exact slices, so they can be quoted as evidence."""
    matches = list(INJECTION.finditer(text))
    if not matches:
        return [(0, len(text))] if text.strip() else []
    before = [m.start() for m in _CUT.finditer(text, 0, matches[0].start() + 1)]
    after = [m.end() for m in _CUT.finditer(text, matches[-1].end())]
    pieces = [(0, before[-1])] if before else []
    pieces += [(after[0], len(text))] if after else []
    clean = []
    for a, b in pieces:
        piece = text[a:b]
        a += len(piece) - len(piece.lstrip(" ,\t"))
        b -= len(piece) - len(piece.rstrip(" ,\t"))
        # A trailing "and"/"then" belonged to the injected part.
        joined = re.search(r"[\s,]+(?:and|then|also|aur)$", text[a:b], re.I)
        b -= len(joined.group()) if joined else 0
        opening = re.match(r"(?:(?:and|then|also|but|aur|please)\s+)+", text[a:b], re.I)
        a += len(opening.group()) if opening else 0
        if b > a and not contains_injection(text[a:b]) and len(re.findall(r"\w+", text[a:b])) > 1:
            clean.append((a, b))
    return clean


def genuine_part(text: str) -> tuple[int, int] | None:
    """The longest genuine piece, or None when the whole text is aimed at the software."""
    return max(genuine_parts(text), key=lambda s: s[1] - s[0], default=None)
