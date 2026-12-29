"""Compare a new client message with the current requirement register and PROPOSE changes.

Nothing here changes a requirement: the caller shows each proposal to a person, who decides.
"""
from __future__ import annotations

import re

from app.services.language import CONCEPTS, concepts_in, fold_script, interpret, read_values, same_date, sounds_like, _OPTIONAL, _POSTPONE, _REMOVE, _SET, _WANT

_STOP = set("a an the and or to of for with in on is are be we i you it this that need needs want required please add change make website site app project new also".split())


# A requirement that limits scope ("English only", "no login", "maximum 3 pages").
_LIMIT = re.compile(r"\b(?:only|no|single|maximum|max|at most|not more than|hidden|without)\b", re.I)
_NO_TOPIC = "Could not tell which feature or topic this refers to."


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _STOP}


def _profile(item) -> dict:
    title_concepts = concepts_in(item.title)
    text = " ".join([item.title, *item.quotes])
    return {
        "item": item,
        "concepts": set(title_concepts or concepts_in(text)),
        "words": _words(item.title),
        "values": read_values(" ".join(item.quotes) or item.title),
        "excluded": bool(_REMOVE.search(fold_script(text))),
        "limit": bool(_LIMIT.search(item.title)),
    }


def _targets(clause: dict, profiles: list[dict]) -> list[dict]:
    """Best-matching register items: shared topic first, then shared title words."""
    words = _words(re.sub(r"\badmin(?:istrator)?\s+approval\b", "approval", clause["original"], flags=re.I))
    scored = []
    for p in profiles:
        score = 3 * len(p["concepts"] & set(clause["concepts"])) + len(p["words"] & words)
        # कैटलॉग and கேலரி are the English words in the register, written in another script.
        score += len(sounds_like(clause["original"], p["words"] - words))
        if score:
            scored.append((score, p))
    if not scored:
        return []
    # A checklist gap ("Budget: missing") must not compete with what the client actually stated.
    if any(p["item"].status != "MISSING" for _, p in scored):
        scored = [(s, p) for s, p in scored if p["item"].status != "MISSING"]
    best = max(s for s, _ in scored)
    top = [p for s, p in scored if s == best]
    # An item on record only as a refusal, with a positive item on the same topic, is not what a new wish refers to.
    if len(top) > 1 and clause["intent"] != "remove" and any(not p["excluded"] for p in top):
        top = [p for p in top if not p["excluded"]]
    return top


def _value_change(new: list[dict], old: list[dict]) -> str | None:
    """'same', 'different', or None when there is nothing comparable."""
    group = lambda v: "when" if v["kind"] in ("date", "relative_date", "duration") else v["kind"]
    verdict = None
    for v in new:
        previous = [o for o in old if group(o) == group(v)]
        if not previous:
            continue
        if any(o["value"] == v["value"] or (o["kind"] == v["kind"] == "date" and same_date(o["raw"], v["raw"])) for o in previous):
            verdict = verdict or "same"
        else:
            return "different"
    return verdict


def _classify(clause: dict, target: dict | None) -> tuple[str, str]:
    intent = clause["intent"]
    if target is None:
        if intent == "add":
            return "addition", "Adds something that is not in the current requirements."
        if intent == "remove":
            return "removal", "Asks to remove something, but it does not match a current requirement."
        if intent == "modify" and clause["concepts"] and clause["normalized"].startswith(("Postpone", "Make optional")):
            return "addition", "Names something that is not in the current requirements, as optional or for later."
        if intent == "modify":
            return "modification", "Asks for a change, but it does not match a current requirement."
        if clause["concepts"]:
            return "addition", "Mentions a topic that is not in the current requirements."
        return "unclassified", "No recognised topic or change wording."
    item = target["item"]
    change = _value_change(clause["values"], target["values"])
    # Staff, people and users are comparable ONLY when both sides explicitly
    # refer to the same administrative-access requirement. Keep other counts separate.
    admin_access = lambda text: bool({"login", "dashboard"} <= set(concepts_in(text)))
    if change is None and item.status == "CONFIRMED" and admin_access(item.title) and admin_access(clause["original"]):
        roles = {"count_users", "count_staff", "count_admins"}
        old_counts = {v["value"] for v in target["values"] if v["kind"] in roles}
        new_counts = {v["value"] for v in clause["values"] if v["kind"] in roles}
        if len(old_counts) == len(new_counts) == 1:
            change = "same" if old_counts == new_counts else "different"
    title = item.title
    if intent == "remove":
        return "removal", f"Removal wording refers to “{title}”."
    if target["excluded"] and intent != "confirm":
        return "contradiction", f"“{title}” was excluded earlier, but this message asks about it again."
    if target["limit"] and intent not in ("confirm", "modify") and change != "same":
        return "contradiction", f"“{title}” sets a limit that this message appears to go beyond."
    if change == "different":
        if intent == "modify":
            return "modification", f"Change wording and a different value for “{title}”."
        return "contradiction", f"A different value is given for “{title}” without saying it replaces the earlier one."
    if intent == "modify":
        return "modification", f"Change wording refers to “{title}”."
    if change == "same":
        return "clarification", f"Repeats the value already recorded for “{title}”."
    if item.status != "CONFIRMED" and not target["excluded"]:
        return "clarification", f"Adds information to the open item “{title}”."
    if intent == "add":
        return "addition", f"Adds to the existing requirement “{title}”."
    return "clarification", f"Gives more detail about “{title}” without changing it."


def _swap_value(title: str, clause_values: list[dict]) -> str | None:
    """The recorded title with its old value replaced by the client's new one, when there is exactly one of each."""
    kinds = {"money", "date", "duration", "pages"} | {v["kind"] for v in clause_values if v["kind"].startswith("count_")}
    new = [v for v in clause_values if v["kind"] in kinds]
    if len(new) != 1:
        return None
    family = {"date", "duration"} if new[0]["kind"] in ("date", "duration") else {new[0]["kind"]}
    old = [v for v in read_values(title) if v["kind"] in family]
    if len(old) != 1 or old[0]["raw"] not in title:
        return None
    raw = new[0]["raw"]
    # Keep the recorded currency when the client gave a bare figure.
    symbol = re.match(r"\s*(₹|\$|rs\.?|inr|usd)\s*", old[0]["raw"], re.I)
    if new[0]["kind"] == "money" and symbol and re.match(r"\d", raw) and not re.search(r"rupe|rs\b|inr|ரூபாய்|रुप", raw, re.I):
        raw = symbol.group() + raw
    if {new[0]["kind"], old[0]["kind"]} == {"date", "duration"}:
        return None  # "in 8 weeks" and a calendar date need different wording around them
    return title.replace(old[0]["raw"], raw, 1)


def suggested_wording(kind: str, clause: dict, target: dict | None) -> str | None:
    """A derived title for the reviewer to accept or edit. It never contains a value the client did not write."""
    if kind not in ("modification", "contradiction") or target is None:
        return None
    title, cue = target["item"].title, fold_script(clause["original"])
    swapped = _swap_value(title, clause["values"])
    if swapped:
        return swapped
    if kind == "modification" and _OPTIONAL.search(cue):
        return f"{title} (optional)"
    if kind == "modification" and _POSTPONE.search(cue):
        return f"{title} (later phase)"
    return None


def _link_replacements(proposals: list[dict], message: str) -> list[dict]:
    """"Online payment venda. Cash on delivery mattum podhum." is one replacement, not two opposite requests."""
    out: list[dict] = []
    for p in proposals:
        prior = out[-1] if out else None
        if (prior and prior["type"] == "removal" and p["type"] != "removal" and p["target_key"]
                and prior["target_key"] == p["target_key"] and p["normalized"].startswith("Limit to")):
            first = message.find(prior["instruction"])
            last = message.find(p["instruction"], first + len(prior["instruction"]))
            if first >= 0 and last >= 0:
                out[-1] = {**p, "type": "modification", "start": prior["start"],
                           "instruction": message[first:last + len(p["instruction"])],
                           "normalized": f"Replace: {prior['normalized']}; {p['normalized']}",
                           "reason": f"Replaces part of “{p['previous']}”: one option is refused and another is named.",
                           "ambiguities": list(dict.fromkeys(prior["ambiguities"] + p["ambiguities"])),
                           "confidence": "uncertain" if prior["ambiguities"] or p["ambiguities"] else "clear"}
                continue
        out.append(p)
    return out


# Choices of which a project normally takes one. Naming a second without change wording is a conflict.
_EXCLUSIVE = [
    {"React": r"\breact\b(?!\s*native)", "Angular": r"\bangular\b", "Vue": r"\bvue(?:\.?js)?\b"},
    {"WordPress": r"\bword\s?press\b", "Shopify": r"\bshopify\b", "Wix": r"\bwix\b"},
    {"MySQL": r"\bmysql\b", "PostgreSQL": r"\bpostgres(?:ql)?\b", "MongoDB": r"\bmongo(?:db)?\b"},
    {"Android only": r"\bandroid[\s-]+only\b|\bonly\s+(?:on\s+)?android\b", "iOS only": r"\b(?:ios|iphone)[\s-]+only\b|\bonly\s+(?:on\s+)?(?:ios|iphone)\b"},
]


# Paying in person and paying online exclude each other once the client says it is the only way.
_ONLINE = re.compile(r"\bonline\b|\bcards?\b|\bupi\b|gateway|razorpay|stripe|paypal|ऑनलाइन|ஆன்லைன்", re.I)
_IN_PERSON = re.compile(
    r"\bcash\b|\bin person\b|\bcash[ -]on[ -]delivery\b|\bcod\b|\bat the (?:desk|counter|shop|store|office|clinic|venue)\b|\b(?:arriv\w*|check[ -]?out)\b|\b(?:counter|shop|office) (?:pe|par|la)\b|\bnerla\b|नकद|नगद|कैश|நேர்ல|நேரில்|ரொக்க|கேஷ்", re.I)
_SOLE = re.compile(r"\bonly\b|\bnothing online\b|\bnot online\b|\bsirf\b|\bhi\b|\bdha+n\b|\bmattum\b|ही(?:\s|$)|सिर्फ|केवल|தான்|மட்டும்", re.I)


def _pays_in_person_instead(clause: dict, target: dict | None) -> bool:
    if target is None or "payment" not in target["concepts"] or not _ONLINE.search(target["item"].title) or target["excluded"] or target["item"].status != "CONFIRMED":
        return False
    text = clause["original"]
    # Alternatives / questions aren't a refusal. Merely delaying payment does not
    # exclude online payment. An exclusive offline channel requires review.
    if clause["hedged"] or clause["conditional"] or re.search(r"\b(?:also|either|or|alternatively|optional)\b|भी|கூட", text, re.I):
        return False
    if not (_IN_PERSON.search(text) and _SOLE.search(text)):
        return False
    # A statement of an exclusive offline channel can conflict with the existing
    # online requirement even when language interpretation sees "nothing online"
    # as a refusal. An explicit removal command still remains a removal.
    if clause["intent"] == "remove":
        return bool(re.search(r"\bonline\s+(?:kuch\s+nah(?:i|in)|vend(?:a|am)|venam)\b|\bnothing online\b", text, re.I)) and not bool(re.search(r"\b(?:remove|drop|delete|cancel|hata|nikaal|nikal)\b", text, re.I))
    return clause["intent"] in ("statement", "confirm", "add")


# Wording that says one choice takes the place of another.
_SWAP = re.compile(r"\b(?:instead|replace|switch|change|rather than|from .+ to)\b|badle|badhila|பதிலா|की जगह|के बजाय", re.I)


def _amounts(proposal: dict) -> set:
    """Money values, or for a budget also bare figures such as "50,000"."""
    found = {v["value"] for v in proposal["values"] if v["kind"] == "money"}
    if not found and "budget" in concepts_in(proposal["instruction"]):
        found = {int(n.replace(",", "")) for n in re.findall(r"(?<![\w/-])\d[\d,]{3,}(?![\w/-])", proposal["instruction"])}
    return found


def _choices(text: str) -> list[set[str]]:
    return [{name for name, rx in group.items() if re.search(rx, text, re.I)} for group in _EXCLUSIVE]


def _mark_conflict(proposal: dict, note: str) -> None:
    proposal["type"] = "contradiction"
    proposal["confidence"] = "uncertain"
    if note not in proposal["ambiguities"]:
        proposal["ambiguities"].append(note)


def _check_conflicts(proposals: list[dict], baseline: list) -> None:
    """Different technologies, or different values, that cannot both be true. Nothing is chosen for the client."""
    live = [p for p in proposals if not any(a.startswith("Looks like") for a in p["ambiguities"])]
    recorded = [(item, _choices(" ".join([item.title, *item.quotes]))) for item in baseline]
    for i, p in enumerate(live):
        named = _choices(p["instruction"])
        replaces = bool(_SWAP.search(p["instruction"])) or p["type"] == "removal"
        for g, names in enumerate(named):
            if not names or replaces:
                continue
            for item, earlier in recorded:
                if earlier[g] and not names & earlier[g]:
                    p["target_key"], p["previous"], p["previous_evidence"] = item.key, item.title, list(item.quotes)
                    _mark_conflict(p, f"{', '.join(sorted(names))} is named, but {', '.join(sorted(earlier[g]))} is already recorded.")
            for other in live[i + 1:]:
                theirs = _choices(other["instruction"])[g]
                if theirs and not names & theirs and other["type"] != "removal":
                    for x in (p, other):
                        _mark_conflict(x, "This message names choices that exclude each other.")
        for other in live[i + 1:]:
            if not p["target_key"] or p["target_key"] != other["target_key"] or "removal" in (p["type"], other["type"]):
                continue
            dates = [{v["value"] for v in x["values"] if v["kind"] == "date"} for x in (p, other)]
            for first, second in ((_amounts(p), _amounts(other)), tuple(dates)):
                if first and second and not first & second:
                    for x in (p, other):
                        _mark_conflict(x, "This message gives two different values for the same requirement.")


def reconcile(baseline: list, message: str) -> list[dict]:
    profiles = [_profile(item) for item in baseline]
    proposals = []
    for clause in interpret(message):
        matches = _targets(clause, profiles)
        # A new topic mentioned alongside "also/add" is an addition, even if other words overlap.
        known = set().union(*(p["concepts"] for p in profiles)) if profiles else set()
        fresh = [c for c in clause["concepts"] if c not in known and c not in ("languages",)]
        if clause["intent"] == "add" and fresh:
            matches = []
        # A wish for a listed thing that shares only a stray word with the register is still something new.
        if clause["intent"] == "add" and matches and not clause["concepts"] and not any(p["excluded"] or p["limit"] for p in matches):
            matches = []
        target = matches[0] if matches else None
        kind, reason = _classify(clause, target)
        if _pays_in_person_instead(clause, target):
            kind, reason = "contradiction", f"Paying only in person cannot be true together with “{target['item'].title}”."
        if clause["suspicious"]:
            # Kept visible for the reviewer, but it can never touch a requirement.
            matches, target = [], None
            kind, reason = "unclassified", "This reads as an instruction to the software, so it is set aside."
        ambiguities = list(clause["ambiguities"])
        # A unique match on the requirement's own words settles the topic.
        if len(matches) == 1:
            ambiguities = [a for a in ambiguities if a != _NO_TOPIC]
        # "Yes, as agreed, right?" restates a record rather than asking for something new.
        if kind == "clarification" and clause["intent"] == "confirm":
            ambiguities = [a for a in ambiguities if not a.startswith("Phrased as a question")]
        if len(matches) > 1:
            ambiguities.append("Could refer to more than one requirement: " + "; ".join(p["item"].title for p in matches[:3]) + ".")
        if target is None and kind in ("removal", "modification"):
            ambiguities.append("No matching requirement was found; choose the one intended.")
        proposals.append({
            "type": kind,
            "target_key": target["item"].key if target else None,
            "previous": target["item"].title if target else None,
            "previous_evidence": list(target["item"].quotes) if target else [],
            "instruction": clause["original"],
            "start": clause["start"], "end": clause["end"],
            "language": clause["language"],
            "normalized": clause["normalized"],
            "values": clause["values"],
            "reason": reason,
            "confidence": "uncertain" if ambiguities or kind == "unclassified" else "clear",
            "ambiguities": ambiguities,
            "topics": [CONCEPTS[c][0] for c in clause["concepts"]],
            "proposed_wording": suggested_wording(kind, clause, target),
            # More than one equally good match: the reviewer picks one or splits the change.
            "candidates": [p["item"].key for p in matches[:6]] if len(matches) > 1 else [],
            "source": "rules",
        })
    proposals = _link_replacements(proposals, message)
    # Opposite instructions about the same item inside one message are a conflict, not a choice.
    for a in proposals:
        for b in proposals:
            if a is not b and a["target_key"] and a["target_key"] == b["target_key"] and a["type"] == "removal" and b["type"] != "removal":
                for p in (a, b):
                    p["type"] = "contradiction"
                    p["confidence"] = "uncertain"
                    note = "This message both removes and keeps the same requirement."
                    if note not in p["ambiguities"]:
                        p["ambiguities"].append(note)
    _check_conflicts(proposals, baseline)
    return proposals
