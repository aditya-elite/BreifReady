"""Deterministic, calendar-validated deadline and duration parsing.

Zero external dependencies (stdlib ``datetime`` + ``calendar`` + ``re``).
Never invents a year, never guesses DD/MM vs MM/DD for ambiguous numeric dates,
never silently rewrites past deadlines, and distinguishes delivery dates from unrelated dates.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

from app.services.textnorm import normalise

_MONTHS: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_NAMES = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))

_WEEKDAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_NUM_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20,
    "thirty": 30,
}
_NUM_WORD_RE = "|".join(sorted(_NUM_WORDS.keys(), key=len, reverse=True))

_CLAUSE_SPLIT = re.compile(r"[;!?\n\u0964]+|\.(?=\s|$)")
_DELIVERY_CUE = re.compile(
    r"\b(?:by|before|due|deliver(?:y|ed|ing)?|deadline|launch(?:ing|ed)?|go[\s-]live|ship(?:ping|ped)?|"
    r"complete(?:d)?|finish(?:ed)?|ready|release(?:d)?|submit(?:ted)?|turnaround|timeline|schedule|"
    r"target\s+date|due\s+date|delivery\s+date|deadline\s+is)\b",
    re.I,
)
_EXPLICIT_DELIVERY_CUE = re.compile(
    r"\b(?:due|deliver(?:y|ed|ing)?|deadline|launch(?:ing|ed)?|go[\s-]live|ship(?:ping|ped)?|"
    r"complete(?:d)?|finish(?:ed)?|ready\s+by|release\s+date|submit(?:ted)?|turnaround|due\s+date|delivery\s+date)\b",
    re.I,
)
_UNRELATED_CUE = re.compile(
    r"\b(?:founded|established|born|meeting|call|sync|demo|interview|workshop|conference|webinar|"
    r"invoice|invoiced|contract\s+signed|signed\s+on|started|since|copyright|anniversary|birthday|"
    r"created\s+on|published\s+on|last\s+updated|event\s+on|hired|graduated|opened\s+(?:in|on)|"
    r"incorporated|registered\s+on|holiday|vacation|trip|visit|appointment)\b",
    re.I,
)
_TENTATIVE_DEADLINE_CUE = re.compile(
    r"\b(?:maybe|perhaps|possibly|tentative(?:ly)?|hopefully|ideally|roughly|approx(?:imately)?|"
    r"around|about|estimate[ds]?|if\s+possible|subject\s+to|could|might|pending|not\s+sure|"
    r"target\s+around|aim(?:ing)?\s+(?:for|to))\b",
    re.I,
)

# Date patterns ordered from most specific to least specific.
_ISO_RE = re.compile(r"(?<![\w])(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})(?![\w])")
_NUMERIC_RE = re.compile(
    r"(?<![\w/.-])(?P<a>\d{1,2})[/.-](?P<b>\d{1,2})[/.-](?P<y>\d{2,4})(?![\w/-]|\.\d)"
)
_DMY_WORD_RE = re.compile(
    rf"(?<![\w])(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MONTH_NAMES})(?:,?\s+(?P<y>\d{{4}}))?(?![\w])",
    re.I,
)
_MDY_WORD_RE = re.compile(
    rf"(?<![\w])(?P<m>{_MONTH_NAMES})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{{4}}))?(?![\w])",
    re.I,
)
_DURATION_RE = re.compile(
    rf"\b(?:(?P<prefix>within|in)\s+)?(?P<n>\d{{1,3}}|{_NUM_WORD_RE})[\s-]+(?P<unit>days?|weeks?|months?)\b",
    re.I,
)
_WEEKDAY_RE = re.compile(
    rf"\b(?:(?P<prefix>by|before|on|next|this)\s+)?(?P<wd>{_WEEKDAYS})\b",
    re.I,
)
_REL_PERIOD_RE = re.compile(
    r"\b(?:(?:by|before|at)\s+)?(?:the\s+)?end\s+of\s+(?:this|the|next)\s+(?:week|month|quarter|year)\b"
    r"|\b(?:(?:by|before|at)\s+)?end\s+of\s+(?:week|month|quarter|year)\b",
    re.I,
)
_EVERY_WEEKDAY_RE = re.compile(rf"\bevery\s+(?P<wd>{_WEEKDAYS})\b", re.I)


@dataclass(frozen=True)
class DeadlineExpr:
    kind: str  # "date" | "duration" | "weekday" | "relative_period" | "cadence"
    status: str  # "valid" | "valid_no_year" | "invalid" | "ambiguous_format" | "ambiguous_year" | "past"
    raw: str
    start: int
    end: int
    parsed_date: date | None = None
    month: int | None = None
    day: int | None = None
    year_specified: bool = False
    duration_days: int | None = None
    duration_months: int | None = None
    weekday: str | None = None
    period: str | None = None
    is_delivery: bool = False
    is_unrelated: bool = False
    is_tentative: bool = False
    reason: str = ""

    @property
    def is_usable(self) -> bool:
        return self.status in ("valid", "valid_no_year")

    def canonical_key(self) -> tuple | None:
        if self.kind == "date" and self.status == "valid" and self.parsed_date:
            return ("date", self.parsed_date)
        if self.kind == "date" and self.status == "valid_no_year" and self.month and self.day:
            return ("month_day", self.month, self.day)
        if self.kind == "duration":
            if self.duration_days is not None:
                return ("days", self.duration_days)
            if self.duration_months is not None:
                return ("months", self.duration_months)
        if self.kind == "weekday" and self.weekday:
            return ("weekday", self.weekday)
        if self.kind == "relative_period" and self.period:
            return ("period", self.period)
        if self.kind == "cadence" and self.weekday:
            return ("weekly_cadence", self.weekday)
        return None


def _clause_around(text: str, start: int, end: int) -> str:
    before = 0
    for m in _CLAUSE_SPLIT.finditer(text):
        if m.end() <= start:
            before = m.end()
        elif m.start() >= end:
            return text[before:m.start()].strip()
    return text[before:].strip()


def _classify_context(text: str, start: int, end: int) -> tuple[bool, bool, bool]:
    """Return (is_delivery, is_unrelated, is_tentative) using the local clause around [start, end)."""
    clause = _clause_around(text, start, end)
    # Narrow window just before the date inside the clause.
    clause_start = max(0, text.rfind(clause, 0, end)) if clause else 0
    rel_start = max(0, start - clause_start)
    pre = clause[:rel_start]
    post = clause[min(len(clause), end - clause_start):]

    has_unrelated_pre = bool(_UNRELATED_CUE.search(pre))
    has_explicit_delivery_pre = bool(_EXPLICIT_DELIVERY_CUE.search(pre))
    has_explicit_delivery_post = bool(re.search(r"^\s*(?:deadline|delivery|due)\b", post, re.I))
    has_delivery_pre = bool(_DELIVERY_CUE.search(pre))
    # If an unrelated cue occurs more recently than any explicit delivery cue, treat as unrelated.
    if has_unrelated_pre:
        last_unrel = max(m.end() for m in _UNRELATED_CUE.finditer(pre))
        last_deliv = max((m.end() for m in _EXPLICIT_DELIVERY_CUE.finditer(pre)), default=-1)
        if last_unrel > last_deliv and not has_explicit_delivery_post:
            return False, True, bool(_TENTATIVE_DEADLINE_CUE.search(clause))

    # Avoid treating pure "in 2020" / "since 2020" or bare numeric dates in unrelated phrases as delivery.
    is_delivery = has_delivery_pre or has_explicit_delivery_post
    is_tentative = bool(_TENTATIVE_DEADLINE_CUE.search(clause))
    return is_delivery, False, is_tentative


def _overlaps(spans: list[tuple[int, int]], s: int, e: int) -> bool:
    return any(s < pe and ps < e for ps, pe in spans)


def _validate_calendar_date(y: int, m: int, d: int) -> tuple[date | None, str]:
    if not (1 <= m <= 12):
        return None, f"month {m} is invalid"
    if y < 1 or y > 9999:
        return None, f"year {y} is out of range"
    max_day = calendar.monthrange(y, m)[1]
    if not (1 <= d <= max_day):
        return None, f"day {d} is invalid for {calendar.month_name[m]} {y}"
    return date(y, m, d), ""


def extract_deadlines(text: str, *, reference_date: date | None = None) -> list[DeadlineExpr]:
    """Extract all calendar dates, relative durations, weekdays, and relative periods from `text`."""
    out: list[DeadlineExpr] = []
    spans: list[tuple[int, int]] = []
    ref = reference_date

    def add(expr: DeadlineExpr) -> None:
        out.append(expr)
        spans.append((expr.start, expr.end))

    # 1. ISO dates: 2026-12-25
    for m in _ISO_RE.finditer(text):
        y, mo, d = int(m.group("y")), int(m.group("m")), int(m.group("d"))
        parsed, err = _validate_calendar_date(y, mo, d)
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        if parsed is None:
            add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is not a valid calendar date ({err})."))
        else:
            st = "past" if (ref and is_del and parsed < ref) else "valid"
            rsn = f"'{m.group(0)}' is before {ref.isoformat()}." if st == "past" else f"Valid calendar date {parsed.isoformat()}."
            add(DeadlineExpr("date", st, m.group(0), m.start(), m.end(), parsed_date=parsed, month=mo, day=d, year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=rsn))

    # 2. Numeric slash/dot/dash dates: 25/12/2026, 05/06/2026, 25/12/26
    for m in _NUMERIC_RE.finditer(text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        a, b = int(m.group("a")), int(m.group("b"))
        y_str = m.group("y")
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        if len(y_str) == 2:
            add(DeadlineExpr("date", "ambiguous_year", m.group(0), m.start(), m.end(), year_specified=False, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' uses a two-digit year; confirm the full four-digit year."))
            continue
        if len(y_str) != 4:
            add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=False, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' has an invalid year."))
            continue
        y = int(y_str)
        if a > 12 and b > 12:
            add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is not a valid calendar date."))
        elif 1 <= a <= 12 and 1 <= b <= 12 and a != b:
            add(DeadlineExpr("date", "ambiguous_format", m.group(0), m.start(), m.end(), year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is ambiguous between DD/MM/YYYY and MM/DD/YYYY."))
        else:
            # Unambiguous: either a == b, or a > 12 (DD/MM), or b > 12 (MM/DD).
            d, mo = (b, a) if (b > 12 and a <= 12) else (a, b)
            parsed, err = _validate_calendar_date(y, mo, d)
            if parsed is None:
                add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is not a valid calendar date ({err})."))
            else:
                st = "past" if (ref and is_del and parsed < ref) else "valid"
                rsn = f"'{m.group(0)}' ({parsed.isoformat()}) is before {ref.isoformat()}." if st == "past" else f"Valid calendar date {parsed.isoformat()}."
                add(DeadlineExpr("date", st, m.group(0), m.start(), m.end(), parsed_date=parsed, month=mo, day=d, year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=rsn))

    # 3. Written month dates (both "25 December 2026" and "December 25, 2026")
    for regex_obj in (_DMY_WORD_RE, _MDY_WORD_RE):
        for m in regex_obj.finditer(text):
            if _overlaps(spans, m.start(), m.end()):
                continue
            d = int(m.group("d"))
            mo = _MONTHS[m.group("m").lower()]
            y_str = m.group("y")
            is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
            if y_str:
                y = int(y_str)
                parsed, err = _validate_calendar_date(y, mo, d)
                if parsed is None:
                    add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is not a valid calendar date ({err})."))
                else:
                    st = "past" if (ref and is_del and parsed < ref) else "valid"
                    rsn = f"'{m.group(0)}' ({parsed.isoformat()}) is before {ref.isoformat()}." if st == "past" else f"Valid calendar date {parsed.isoformat()}."
                    add(DeadlineExpr("date", st, m.group(0), m.start(), m.end(), parsed_date=parsed, month=mo, day=d, year_specified=True, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=rsn))
            else:
                # Validate day/month using leap year 2024 so "29 February" is accepted structurally.
                _, err = _validate_calendar_date(2024, mo, d)
                if err:
                    add(DeadlineExpr("date", "invalid", m.group(0), m.start(), m.end(), year_specified=False, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"'{m.group(0)}' is not a valid calendar date ({err})."))
                else:
                    add(DeadlineExpr("date", "valid_no_year", m.group(0), m.start(), m.end(), month=mo, day=d, year_specified=False, is_delivery=is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Date '{m.group(0)}' has no year; preserved without inventing a year."))

    # 4. Relative period: "at the end of this month", "end of next week"
    for m in _REL_PERIOD_RE.finditer(text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        raw_norm = normalise(m.group(0))
        period = re.sub(r"^(?:by|before|at)\s+", "", raw_norm)
        period = re.sub(r"^the\s+", "", period)
        # Relative deadline phrase itself signals timeline unless explicitly unrelated.
        add(DeadlineExpr("relative_period", "valid", m.group(0), m.start(), m.end(), period=period, is_delivery=not is_unrel, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Relative deadline '{period}' preserved without inventing an absolute date."))

    # 5. Relative durations: "within two weeks", "in 10 days", "two-week deadline"
    for m in _DURATION_RE.finditer(text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        n_raw = m.group("n").lower()
        n = int(n_raw) if n_raw.isdigit() else _NUM_WORDS.get(n_raw)
        if n is None or n <= 0:
            continue
        unit = m.group("unit").lower().rstrip("s")
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        has_prefix = bool(m.group("prefix"))
        # "two-week deadline" / "within two weeks" / "in 10 days" count as delivery unless unrelated.
        clause = _clause_around(text, m.start(), m.end())
        dur_is_del = (not is_unrel) and (is_del or has_prefix or bool(re.search(r"\b(?:deadline|deliver|delivery|due|launch|ship|complete|finish|ready|turnaround)\b", clause, re.I)))
        if unit == "month":
            add(DeadlineExpr("duration", "valid", m.group(0), m.start(), m.end(), duration_months=n, is_delivery=dur_is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Relative duration {n} month(s) preserved without inventing an absolute date."))
        else:
            days = n * (7 if unit == "week" else 1)
            add(DeadlineExpr("duration", "valid", m.group(0), m.start(), m.end(), duration_days=days, is_delivery=dur_is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Relative duration {days} day(s) preserved without inventing an absolute date."))

    # 6. Recurring weekly cadence: "every Monday"
    for m in _EVERY_WEEKDAY_RE.finditer(text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        wd = m.group("wd").lower()
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        add(DeadlineExpr("cadence", "valid", m.group(0), m.start(), m.end(), weekday=wd, is_delivery=False, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Recurring weekly cadence (every {wd.title()})."))

    # 7. Weekday deadline: "by Friday", "next Monday"
    for m in _WEEKDAY_RE.finditer(text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        prefix = (m.group("prefix") or "").lower()
        wd = m.group("wd").lower()
        is_del, is_unrel, is_tent = _classify_context(text, m.start(), m.end())
        wd_is_del = (not is_unrel) and (is_del or prefix in ("by", "before"))
        if not wd_is_del and not is_unrel:
            continue  # Bare weekday mention with no delivery context is ignored.
        add(DeadlineExpr("weekday", "valid", m.group(0), m.start(), m.end(), weekday=wd, is_delivery=wd_is_del, is_unrelated=is_unrel, is_tentative=is_tent, reason=f"Relative weekday deadline ({wd.title()}) preserved without inventing an absolute date."))

    out.sort(key=lambda e: e.start)
    return out


_DEADLINE_CLAIM_RE = re.compile(
    r"\b(?:deadline|deliver(?:y|ed)?|due(?:\s+date)?|launch(?:\s+date)?|ship(?:\s+by)?|release\s+date|"
    r"timeline|schedule|turnaround|completion\s+date|go[\s-]live|target\s+date)\b",
    re.I,
)
_WEEKLY_CLAIM_RE = re.compile(r"\bweekly\b", re.I)


def is_deadline_claim(text: str) -> bool:
    """True when a requirement title/description expresses a deadline/delivery date or duration."""
    return bool(_DEADLINE_CLAIM_RE.search(text) or extract_deadlines(text))


def is_weekly_cadence_claim(text: str) -> bool:
    return bool(_WEEKLY_CLAIM_RE.search(text))
