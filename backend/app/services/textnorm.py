"""Text normalisation shared by the verifier and the semantic-support check.

Comparison-only: the ORIGINAL text is never modified; this builds a folded copy plus an index map.
"""
from __future__ import annotations

import unicodedata

_TYPOGRAPHIC: dict[str, str] = {
    # single quotes / apostrophes
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u02bc": "'", "\u00b4": "'",
    # double quotes
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    # dashes and minus
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
    "\u2015": "-", "\u2212": "-",
}

# Invisible characters that never matter for matching and often sneak into pasted text:
# soft hyphen, zero-width space, word joiner, BOM. (ZWJ/ZWNJ are NOT dropped: they are
# meaningful in emoji sequences and Indic/Persian scripts.)
_IGNORABLE = frozenset({"\u00ad", "\u200b", "\u2060", "\ufeff"})


def _fold_char(ch: str) -> str:
    ch = _TYPOGRAPHIC.get(ch, ch)
    s = unicodedata.normalize("NFKC", ch).casefold()
    return unicodedata.normalize("NFKC", s)


def normalise_with_map(original: str) -> tuple[str, list[int]]:
    """Return ``(normalised, idx_map)``. ``len(idx_map) == len(normalised)``."""
    chars: list[str] = []
    idx: list[int] = []
    prev_space = False
    for pos, ch in enumerate(original):
        if ch in _IGNORABLE:
            continue
        if ch.isspace():
            if not prev_space:
                chars.append(" ")
                idx.append(pos)  # whitespace run -> one space, mapped to its first character
            prev_space = True
            continue
        prev_space = False
        for out in _fold_char(ch):
            chars.append(out)
            idx.append(pos)  # every output char points back to its source char
    return "".join(chars), idx


def normalise(text: str) -> str:
    return normalise_with_map(text)[0]


def to_utf16(original: str, start_cp: int, end_cp: int) -> tuple[int, int]:
    """Convert code-point offsets (Python) into UTF-16 code-unit offsets (JavaScript)."""
    start16 = len(original[:start_cp].encode("utf-16-le", "surrogatepass")) // 2
    end16 = start16 + len(original[start_cp:end_cp].encode("utf-16-le", "surrogatepass")) // 2
    return start16, end16
