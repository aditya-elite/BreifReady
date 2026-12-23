"""verifier.py: normalisation, index map, grapheme safety, UTF-16 offsets, self-check."""
from __future__ import annotations

import random

import pytest

from app.services.verifier import (
    TextIndex,
    build_backend_evidence,
    locate,
    normalise,
    normalise_with_map,
    to_utf16,
)

from .conftest import SAMPLE_TEXT

ZWJ_FAMILY = "\U0001F468\u200D\U0001F469\u200D\U0001F467"  # 5 code points, 8 UTF-16 units
GRIN = "\U0001F600"  # 1 code point, 2 UTF-16 units


def utf16_slice(text: str, start: int, end: int) -> str:
    """Slice like JavaScript does: by UTF-16 code units (decoded from UTF-16-LE bytes)."""
    raw = text.encode("utf-16-le")
    return raw[start * 2 : end * 2].decode("utf-16-le")


def assert_exact_highlight(text: str, match, expected: str) -> None:
    assert match.exists and match.has_highlight, match
    assert match.matched_text == expected
    # Offsets are UTF-16 code units and decoding the UTF-16-LE slice reproduces the text.
    assert utf16_slice(text, match.start16, match.end16) == expected
    # Code-point offsets agree with the same slice.
    assert text[match.start_cp : match.end_cp] == expected


# ---------------------------------------------------------------- plain ASCII


def test_ascii_offsets_match_sample_from_proposal():
    m = locate(SAMPLE_TEXT, "Build a modern website")
    assert (m.start16, m.end16) == (0, 22)
    assert_exact_highlight(SAMPLE_TEXT, m, "Build a modern website")

    m = locate(SAMPLE_TEXT, "login functionality")
    assert (m.start16, m.end16) == (28, 47)

    m = locate(SAMPLE_TEXT, "modern")
    assert (m.start16, m.end16) == (8, 14)

    m = locate(SAMPLE_TEXT, "ASAP")
    assert_exact_highlight(SAMPLE_TEXT, m, "ASAP")


def test_match_is_case_insensitive_but_returns_original_casing():
    m = locate(SAMPLE_TEXT, "asap")
    assert_exact_highlight(SAMPLE_TEXT, m, "ASAP")


def test_quote_surrounding_whitespace_is_stripped():
    m = locate(SAMPLE_TEXT, "   modern \n")
    assert_exact_highlight(SAMPLE_TEXT, m, "modern")


@pytest.mark.parametrize("quote", ["", "   ", "\n\t", "\u00a0"])
def test_empty_quote_does_not_exist(quote):
    assert locate(SAMPLE_TEXT, quote).exists is False


def test_missing_quote_does_not_exist():
    m = locate(SAMPLE_TEXT, "responsive design")
    assert m.exists is False and not m.has_highlight
    ev = build_backend_evidence(m)
    assert ev.verified is False and ev.start is None and ev.matched_text is None


def test_original_string_is_never_modified():
    original = "  Build\r\n a   site\t\n"
    snapshot = str(original)
    TextIndex(original).locate("build a site")
    assert original == snapshot


# ---------------------------------------------------------------- emoji / UTF-16


def test_single_emoji_before_quote_shifts_utf16_by_one():
    text = f"Hi {GRIN} build a modern site"
    m = locate(text, "modern")
    assert m.start_cp == 13 and m.start16 == 14  # the example from the proposal
    assert_exact_highlight(text, m, "modern")


def test_emoji_inside_quote():
    text = f"Make it {GRIN} fun and modern please"
    m = locate(text, f"it {GRIN} fun")
    assert_exact_highlight(text, m, f"it {GRIN} fun")
    assert m.end16 - m.start16 == len(f"it {GRIN} fun") + 1


def test_emoji_after_quote_does_not_change_offsets():
    text = f"Build a modern site {GRIN}{GRIN}"
    m = locate(text, "modern")
    assert (m.start_cp, m.start16) == (8, 8)
    assert_exact_highlight(text, m, "modern")


def test_multiple_emoji_before_quote_accumulate():
    text = f"{GRIN}{GRIN}{GRIN} modern"
    m = locate(text, "modern")
    assert m.start_cp == 4 and m.start16 == 7
    assert_exact_highlight(text, m, "modern")


def test_zwj_emoji_before_quote():
    text = f"{ZWJ_FAMILY} we need a modern logo"
    m = locate(text, "modern")
    assert m.start_cp == 5 + 1 + len("we need a ")
    assert m.start16 == 8 + 1 + len("we need a ")
    assert_exact_highlight(text, m, "modern")


def test_zwj_emoji_whole_sequence_inside_quote_is_highlighted():
    text = f"x {ZWJ_FAMILY} y"
    m = locate(text, ZWJ_FAMILY)
    assert_exact_highlight(text, m, ZWJ_FAMILY)
    assert (m.end16 - m.start16) == 8


def test_zwj_emoji_partial_quote_exists_but_is_not_highlighted():
    text = f"x {ZWJ_FAMILY} y"
    m = locate(text, "\U0001F468")  # first emoji of the ZWJ sequence only
    assert m.exists is True
    assert not m.has_highlight  # would split a grapheme cluster, and the self-check fails
    ev = build_backend_evidence(m)
    assert ev.verified is True and ev.start is None and ev.end is None and ev.matched_text is None


def test_variation_selector_cluster_is_not_split():
    heart = "\u2764\ufe0f"  # red heart = heart + VS16
    text = f"we {heart} it"
    assert_exact_highlight(text, locate(text, heart), heart)
    partial = locate(text, "\u2764")
    assert partial.exists and not partial.has_highlight


# ---------------------------------------------------------------- line endings, spaces


def test_crlf_text_is_indexed_unchanged():
    text = "Build a site.\r\nWith login.\r\nAnd admin."
    m = locate(text, "site. With login")  # quote uses a single space for the CRLF
    assert_exact_highlight(text, m, "site.\r\nWith login")
    assert text[m.start_cp : m.end_cp].count("\r\n") == 1


def test_quote_with_lf_matches_crlf_original():
    text = "line one\r\nline two"
    m = locate(text, "one\nline")
    assert_exact_highlight(text, m, "one\r\nline")


def test_mixed_line_endings_offsets():
    text = "a\r\nb\nc\rd modern e"
    m = locate(text, "modern")
    assert m.start16 == text.index("modern")
    assert_exact_highlight(text, m, "modern")
    m2 = locate(text, "b c d")
    assert_exact_highlight(text, m2, "b\nc\rd")


def test_non_breaking_space_and_tabs_and_runs_collapse():
    text = "Build\u00a0a\u00a0\u00a0modern\t\twebsite"
    m = locate(text, "build a modern website")
    assert_exact_highlight(text, m, text)


def test_idx_map_maps_whitespace_run_to_first_whitespace_char():
    original = "a \r\n b"
    normalised, idx = normalise_with_map(original)
    assert normalised == "a b"
    assert idx == [0, 1, 5]  # the single space maps to the FIRST whitespace char (index 1)


# ---------------------------------------------------------------- typography


def test_curly_quotes_and_dashes_match_straight_versions():
    text = "It\u2019s a \u201cmodern\u201d site \u2014 fast"
    m = locate(text, "it's a \"modern\" site - fast")
    assert_exact_highlight(text, m, text)


def test_straight_text_matches_curly_quote():
    text = 'He said "fast" and it\'s urgent'
    m = locate(text, "\u201cfast\u201d and it\u2019s urgent")
    assert_exact_highlight(text, m, '"fast" and it\'s urgent')


def test_nfkc_fullwidth_and_ligature():
    text = "Need \uff2d\uff4f\uff44\uff45\uff52\uff4e \ufb01rst draft"  # fullwidth Modern, 'ﬁ' ligature
    m = locate(text, "modern first draft")
    assert m.exists
    assert_exact_highlight(text, m, "\uff2d\uff4f\uff44\uff45\uff52\uff4e \ufb01rst draft")


def test_zero_width_space_is_ignored_in_matching():
    text = "mod\u200bern website"
    m = locate(text, "modern website")
    assert_exact_highlight(text, m, text)


# ---------------------------------------------------------------- Indic scripts


TAMIL = "\u0b87\u0ba8\u0bcd\u0ba4 \u0b9a\u0bc6\u0baf\u0bb2\u0bbf \u0bb5\u0bc7\u0ba3\u0bcd\u0b9f\u0bc1\u0bae\u0bcd"  # இந்த செயலி வேண்டும்
DEVANAGARI = "\u092e\u0941\u091d\u0947 \u0935\u0947\u092c\u0938\u093e\u0907\u091f \u091a\u093e\u0939\u093f\u090f"  # मुझे वेबसाइट चाहिए


def test_tamil_word_with_combining_marks_is_highlighted_exactly():
    word = "\u0b9a\u0bc6\u0baf\u0bb2\u0bbf"  # செயலி
    text = f"Emoji {GRIN} then {TAMIL}"
    m = locate(text, word)
    assert_exact_highlight(text, m, word)


def test_tamil_prefix_cutting_a_cluster_is_not_highlighted():
    # "ச" is the base consonant of "செ"; quoting only the base splits the cluster.
    m = locate(TAMIL, "\u0b9a")
    assert m.exists is True
    assert not m.has_highlight


def test_devanagari_word_is_highlighted_exactly():
    word = "\u0935\u0947\u092c\u0938\u093e\u0907\u091f"  # वेबसाइट
    m = locate(DEVANAGARI, word)
    assert_exact_highlight(DEVANAGARI, m, word)


def test_devanagari_base_consonant_only_is_not_highlighted():
    m = locate(DEVANAGARI, "\u092e")  # म without the following vowel sign ु
    assert m.exists is True
    assert not m.has_highlight


def test_devanagari_conjunct_cluster_matches_whole():
    text = "\u0915\u094d\u0937 school"  # क्ष conjunct
    m = locate(text, "\u0915\u094d\u0937")
    assert_exact_highlight(text, m, "\u0915\u094d\u0937")


# ---------------------------------------------------------------- repeated quotes


def test_repeated_quote_marks_multiple_matches_and_uses_first():
    text = "fast site. fast checkout. fast admin."
    m = locate(text, "fast")
    assert m.multiple_matches is True
    assert m.start_cp == 0
    assert_exact_highlight(text, m, "fast")
    ev = build_backend_evidence(m)
    assert ev.multiple_matches is True and ev.start == 0


def test_single_occurrence_is_not_multiple():
    assert locate(SAMPLE_TEXT, "dashboard").multiple_matches is False


def test_overlapping_occurrences_count_as_multiple():
    assert locate("aaa", "aa").multiple_matches is True


# ---------------------------------------------------------------- self-check failure


def test_self_check_failure_omits_offsets_but_keeps_verified():
    # 'ß' case-folds to 'ss'. Quoting a single 's' matches half of the fold: the mapped slice
    # ('ß') normalises to 'ss' != 's', so the highlight must be omitted, not guessed.
    text = "Stra\u00dfe frei"
    m = locate(text, "stras")
    assert m.exists is True
    assert not m.has_highlight
    ev = build_backend_evidence(m)
    assert ev.verified is True
    assert ev.start is None and ev.end is None and ev.matched_text is None


def test_self_check_failure_does_not_crash_serialisation():
    ev = build_backend_evidence(locate("Stra\u00dfe", "stras"))
    dumped = ev.model_dump()
    assert dumped["verified"] is True and dumped["start"] is None


def test_full_fold_expansion_is_highlighted_when_aligned():
    text = "Stra\u00dfe frei"
    assert_exact_highlight(text, locate(text, "strasse"), "Stra\u00dfe")


# ---------------------------------------------------------------- to_utf16 + map invariants


def test_to_utf16_direct():
    text = f"ab{GRIN}cd"
    assert to_utf16(text, 0, 2) == (0, 2)
    assert to_utf16(text, 2, 3) == (2, 4)
    assert to_utf16(text, 3, 5) == (4, 6)


@pytest.mark.parametrize(
    "text",
    [
        SAMPLE_TEXT,
        f"{GRIN} a\r\n\u00a0b  c \u2019quoted\u2019 {ZWJ_FAMILY} end",
        TAMIL,
        DEVANAGARI,
        "Stra\u00dfe \u0130stanbul \ufb01nal",
    ],
)
def test_idx_map_invariants(text):
    normalised, idx = normalise_with_map(text)
    assert len(idx) == len(normalised)
    assert all(0 <= i < len(text) for i in idx)
    assert idx == sorted(idx)


def test_fuzz_every_returned_highlight_is_exact():
    """Randomised property test: whenever a highlight is produced it must be provably
    correct, both in code points and in UTF-16 code units."""
    corpus = [
        f"Hi {GRIN} build\r\n a  modern\u00a0site \u201cfast\u201d \u2014 {ZWJ_FAMILY} login",
        TAMIL + " " + DEVANAGARI + f" {GRIN} {SAMPLE_TEXT}",
        "Stra\u00dfe \ufb01rst \u2764\ufe0f heart\tTab\r\nCRLF end",
    ]
    rng = random.Random(1234)
    checked = 0
    for text in corpus:
        index = TextIndex(text)
        for _ in range(400):
            a = rng.randrange(0, len(text))
            b = rng.randrange(a + 1, min(len(text), a + 25) + 1)
            sub = text[a:b]
            if not sub.strip():
                continue
            m = index.locate(sub)
            assert m.exists, repr(sub)  # a literal substring always exists
            if m.has_highlight:
                checked += 1
                assert utf16_slice(text, m.start16, m.end16) == m.matched_text
                assert text[m.start_cp : m.end_cp] == m.matched_text
                assert normalise(m.matched_text).strip() == normalise(sub).strip()
    assert checked > 200
