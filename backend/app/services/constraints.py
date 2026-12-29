"""Deterministic quantitative constraint extraction; exact Decimal arithmetic.
No currency conversion and no assumption that two different metrics are comparable.
Supports shorthand magnitude suffixes (5k, 1.5k, 2m, 1 lakh) and number words (two weeks, five pages).
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_NUM_WORDS: dict[str, str] = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30",
}
# Western (120,000) and Indian (1,20,000) digit grouping.
_NUM = r"(?:\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?:\.\d+)?"
_MAG = r"(?:k|m|lakh|lakhs|lac|lacs|crore|crores)?"
_CCY = r"(?:US\$|USD|INR|EUR|GBP|₹|\$|€|£|rupees?|रुपये|रुपए|ரூபாய்|(?<![A-Za-z])rs\b\.?)"
_UNIT = r"(?:milliseconds?|msecs?|ms|seconds?|secs?|s|minutes?|mins?|hours?|hrs?|days?|weeks?|pages?|users?|requests?\s*(?:/s|per\s+second)|req/s|(?:kib|mib|gib|kb|mb|gb|bytes?)|%)"
_WORD_NUM = "|".join(_NUM_WORDS.keys())
_PATTERN = re.compile(
    rf"(?P<currency>{_CCY})\s*(?P<money>{_NUM})(?P<money_mag>\s*(?:k|m|lakhs?|lacs?|crores?)\b)?(?!\d|[.,]\d)"
    rf"|(?<![\w.])(?P<num>{_NUM})(?P<num_mag>(?:k|m|lakhs?|lacs?|crores?)(?!\w)|\s+(?:lakhs?|lacs?|crores?)\b)?\s*(?P<suffix>{_CCY}|{_UNIT})(?![\w])"
    rf"|\b(?P<wnum>{_WORD_NUM})[\s-]+(?P<wsuffix>{_UNIT})(?![\w])",
    re.I,
)
_CURRENCIES = {"₹": "INR", "inr": "INR", "rupee": "INR", "rupees": "INR", "rs": "INR", "रुपये": "INR", "रुपए": "INR", "ரூபாய்": "INR", "rs.": "INR", "usd": "USD", "us$": "USD", "$": "DOLLAR_SYMBOL", "eur": "EUR", "€": "EUR", "gbp": "GBP", "£": "POUND_SYMBOL"}
_NON_BUDGET_MONEY = re.compile(r"\b(?:fee|shipping|tax|gst|vat|discount|refund|salary|revenue|penalty|fine|deposit|commission|hosting\s+cost|subscription)\b", re.I)
_MAG_MULT = {
    "": Decimal(1),
    "k": Decimal(1000),
    "m": Decimal(1000000),
    "lakh": Decimal(100000),
    "lakhs": Decimal(100000),
    "lac": Decimal(100000),
    "lacs": Decimal(100000),
    "crore": Decimal(10000000),
    "crores": Decimal(10000000),
}
_COMPARATORS = [
    (r"\b(?:must\s+not\s+exceed|cannot\s+exceed|can\s+not\s+exceed|not\s+exceed|no\s+more\s+than|at\s+most|up\s+to|maximum(?:\s+of)?|within)\s*$|≤\s*$|<=\s*$", "le"),
    (r"\b(?:less\s+than|under|below)\s*$|<\s*$", "lt"),
    (r"\b(?:at\s+least|minimum(?:\s+of)?|no\s+less\s+than)\s*$|≥\s*$|>=\s*$", "ge"),
    (r"\b(?:more\s+than|over|above)\s*$|>\s*$", "gt"),
    (r"\b(?:around|about|approximately|roughly)\s*$|~\s*$", "approx"),
]


@dataclass(frozen=True)
class Constraint:
    metric: str
    comparator: str
    value: Decimal
    unit: str
    canonical_value: Decimal
    canonical_unit: str
    source: str
    start: int
    end: int


def _unit(unit: str) -> tuple[str, str, Decimal]:
    u = unit.lower().strip()
    if u in _CURRENCIES:
        return "money", _CURRENCIES[u], Decimal(1)
    if u in ("ms", "msec", "msecs", "millisecond", "milliseconds"):
        return "time", "ms", Decimal(1)
    if u in ("s", "sec", "secs", "second", "seconds"):
        return "time", "ms", Decimal(1000)
    if u in ("min", "mins", "minute", "minutes"):
        return "time", "ms", Decimal(60000)
    if u in ("hr", "hrs", "hour", "hours"):
        return "time", "ms", Decimal(3600000)
    if u in ("day", "days"):
        return "time", "ms", Decimal(86400000)
    if u in ("week", "weeks"):
        return "time", "ms", Decimal(604800000)
    if u in ("kb", "mb", "gb", "kib", "mib", "gib", "byte", "bytes"):
        power = {"kb": 1000, "mb": 1000000, "gb": 1000000000, "kib": 1024, "mib": 1048576, "gib": 1073741824, "byte": 1, "bytes": 1}
        return "data_size", "bytes", Decimal(power[u])
    if u.startswith("req"):
        return "throughput", "requests/s", Decimal(1)
    if u.startswith("page"):
        return "page_count", "pages", Decimal(1)
    if u.startswith("user"):
        return "user_count", "users", Decimal(1)
    return "percentage", "%", Decimal(1)


def extract_constraints(text: str) -> list[Constraint]:
    results = []
    for m in _PATTERN.finditer(text):
        # Avoid interpreting the second fragment of a malformed numeric grouping.
        if m.start() and text[m.start() - 1] in "0123456789.,":
            continue
        if m.group("wnum"):
            raw_num = _NUM_WORDS[m.group("wnum").lower()]
            raw_unit = m.group("wsuffix")
            mag_raw = ""
        else:
            raw_num = m.group("money") or m.group("num")
            raw_unit = m.group("currency") or m.group("suffix")
            mag_raw = (m.group("money_mag") or m.group("num_mag") or "").strip().lower()
        # Guard: avoid treating "5m" (minutes/meters) as 5,000,000 unless paired with currency or users/requests.
        if mag_raw == "m" and not (m.group("currency") or raw_unit.lower() in _CURRENCIES or raw_unit.lower().startswith(("user", "req"))):
            continue
        # Guard: avoid matching "5k" as "5 kb" when suffix starts with unit bytes.
        try:
            mult = _MAG_MULT[mag_raw]
            value = Decimal(raw_num.replace(",", "")) * mult
        except (InvalidOperation, KeyError):
            continue
        if not value.is_finite() or value < 0:
            continue
        metric, canonical_unit, factor = _unit(raw_unit)
        pre = text[max(0, m.start() - 55):m.start()]
        # narrow context; cannot associate a quantity with an unrelated earlier metric
        context = re.split(r"[;.!?\n]|,\s+(?=[A-Za-z])", pre)[-1].lower()
        if metric == "money":
            if _NON_BUDGET_MONEY.search(context):
                metric = "fee_or_other_money"
            elif re.search(r"\bbudget\b|बजट|பட்ஜெட்", context):
                metric = "budget"
            else:
                metric = "money"
        elif metric == "data_size":
            if re.search(r"\b(?:upload|attachment|file size)\b", context):
                metric = "upload_size"
            elif re.search(r"\b(?:storage|disk|capacity)\b", context):
                metric = "storage"
        elif metric == "time":
            if re.search(r"\b(?:response|latency|load time|loading|timeout)\b", context):
                metric = "latency"
            elif re.search(r"\b(?:deadline|deliver|delivery|duration|complete|ship)\b", context):
                metric = "delivery_duration"
        op = "eq"
        start = m.start()
        for pattern, cmp in _COMPARATORS:
            match = re.search(pattern, pre, re.I)
            if match:
                op = cmp
                start = max(0, m.start() - len(pre)) + match.start()
                break
        tail = text[m.end():m.end() + 14]
        post = re.match(r"\s*(or less|or more|maximum|minimum)\b", tail, re.I)
        end = m.end()
        if post and op == "eq":
            op = "le" if post.group(1).lower() in ("or less", "maximum") else "ge"
            end = m.end() + post.end()
        elif op == "eq" and metric in ("time", "delivery_duration") and raw_unit.lower().startswith(("day", "week")) and re.search(r"\b(?:deliver|delivery|due|deadline|ready|complete|finish|ship)\b", context, re.I) and re.search(r"\bin\s*$", pre, re.I):
            # "Deliver in 14 days" is equivalent to "within 14 days" (<= 14 days) in delivery context.
            metric = "delivery_duration"
            op = "le"
        elif op == "eq" and metric == "time" and re.match(r"^\s+deadline\b", tail, re.I) and raw_unit.lower().startswith(("day", "week")):
            # "Two-week deadline" inherently denotes "within two weeks" (<= 14 days).
            metric = "delivery_duration"
            op = "le"
        elif op == "le" and metric == "time" and raw_unit.lower().startswith(("day", "week")) and re.search(r"\bwithin\b", pre, re.I):
            metric = "delivery_duration"
        # Range is deliberately not normalized to two equalities.
        if re.search(r"\b(?:between|from)\s+(?:(?:₹|\$|USD|INR|EUR|GBP)\s*)?\d+[\d,.]*(?:\s*(?:k|m|lakhs?|\w+))?\s*(?:and|to|[-–])\s*$|\bbetween\s*$", pre, re.I):
            op = "range_review"
        if re.match(r"\s*(?:and|to|[-–])\s*(?:₹|\$|USD|INR|EUR|GBP)?\s*\d", text[m.end():], re.I) and re.search(r"\b(?:between|from)\b", context):
            op = "range_review"
        results.append(Constraint(metric, op, value, raw_unit, value * factor, canonical_unit, text[start:end], start, end))
    return results


def comparable(a: Constraint, b: Constraint, *, allow_generic_money: bool = False) -> bool:
    if a.canonical_unit != b.canonical_unit:
        return False
    if a.metric == b.metric:
        return True
    # Allow a bare quote like "5k INR" (metric="money") to satisfy "Budget of INR 5000" (metric="budget")
    # ONLY when caller verifies source context is not a fee/shipping/tax/etc.
    if allow_generic_money and {a.metric, b.metric} == {"money", "budget"}:
        return True
    return False


def constraint_risk(claim: str, evidence: str, original: str | None = None) -> str | None:
    target = extract_constraints(claim)
    source = extract_constraints(evidence)
    if source and not target and re.search(r"\d", claim):
        return "A numeric claim dropped the source unit or currency."
    # If a quote is a short money token ("5k INR"), check full source context for non-budget cues.
    allow_generic_money = True
    if original and source:
        for sc in source:
            if sc.metric == "money":
                pos = original.find(evidence)
                if pos != -1:
                    pre = original[max(0, pos - 40):pos]
                    clause_pre = re.split(r"[;.!?\n]", pre)[-1]
                    if _NON_BUDGET_MONEY.search(clause_pre):
                        allow_generic_money = False
                        break
    for a in target:
        if a.comparator in ("approx", "range_review"):
            return "Numerical range or estimate requires explicit review."
        if not any(
            comparable(a, b, allow_generic_money=allow_generic_money)
            and a.canonical_value == b.canonical_value
            and a.comparator == b.comparator
            for b in source
        ):
            return "Numerical constraint, comparator, metric, unit or currency does not match source evidence."
    return None


def incompatible(a: Constraint, b: Constraint) -> bool:
    """Exact values and intervals only; estimates and unparsed ranges remain unresolved."""
    if not comparable(a, b) or a.comparator in ("approx", "range_review") or b.comparator in ("approx", "range_review"):
        return False

    def permits(c: Constraint, v: Decimal) -> bool:
        return {"eq": v == c.canonical_value, "lt": v < c.canonical_value, "le": v <= c.canonical_value, "gt": v > c.canonical_value, "ge": v >= c.canonical_value}.get(c.comparator, True)

    if a.comparator == "eq":
        return not permits(b, a.canonical_value)
    if b.comparator == "eq":
        return not permits(a, b.canonical_value)
    lower = next((c for c in (a, b) if c.comparator in ("gt", "ge")), None)
    upper = next((c for c in (a, b) if c.comparator in ("lt", "le")), None)
    if lower is None or upper is None:
        return False
    return lower.canonical_value > upper.canonical_value or (lower.canonical_value == upper.canonical_value and (lower.comparator == "gt" or upper.comparator == "lt"))
