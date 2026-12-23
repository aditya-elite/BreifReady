"""Context-aware ambiguity rules (deterministic, no extra LLM call).

A vague word is only useful if it leads to the RIGHT question for THIS project. "modern" in an
online store needs a visual-style question; "ASAP" needs a date and milestones; "fast" means page
load time for a website but request latency for an API, and delivery speed in "complete it fast".

The model nominates which phrase is vague (and the verifier checks it exists). This module decides
what that phrase means in the project's context and what to ask. When no rule matches, the model's own
clarification is kept, so unusual wording still works.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.common import Priority, ProjectType
from app.services.textnorm import normalise

SCHEDULE_QUESTION = "What is the expected delivery date or project duration, and are there fixed delivery milestones?"
SCHEDULE_TOPIC = "the expected delivery date and any milestones"


@dataclass(frozen=True)
class Ambiguity:
    category: str
    clarification: str  # goes into "clarification_needed" and the To-be-confirmed line
    question: str  # client-facing question
    topic: str  # noun phrase used by the clarification message
    priority: Priority
    group: str | None = None  # items sharing a group are asked about in ONE question


# category -> phrases (matched on word boundaries against normalised text)
_PHRASES: dict[str, tuple[str, ...]] = {
    "visual_design": (
        "modern", "clean", "professional", "elegant", "sleek", "beautiful", "nice", "attractive",
        "creative", "unique", "minimalist", "minimal", "stylish", "polished", "eye-catching", "look and feel",
        "good-looking", "good looking", "classy", "trendy", "fresh",
    ),
    "timeline": (
        "asap", "as soon as possible", "urgent", "urgently", "immediately", "soon", "quickly",
        "right away", "quick turnaround", "fast turnaround", "short time", "in no time", "rush",
    ),
    "performance": ("fast", "quick", "lightweight", "snappy", "high performance", "high-performance", "speedy"),
    "usability": ("user-friendly", "user friendly", "intuitive", "easy to use", "easy-to-use", "seamless", "easy"),
    "budget": ("affordable", "cheap", "low-cost", "low cost", "reasonable", "budget-friendly", "inexpensive", "economical"),
    "quality": ("premium", "high-quality", "high quality", "robust", "reliable", "top-notch", "best-in-class", "world-class"),
    "security": ("secure", "safe", "secure payments"),
    "scalability": ("scalable", "high traffic", "many users", "millions of users", "large scale", "large-scale"),
    "responsive": ("responsive", "mobile-friendly", "mobile friendly", "works on all devices"),
    "flexibility": ("flexible", "customizable", "customisable", "configurable", "extensible"),
    "scope_size": ("simple", "basic", "small", "standard"),
    "scope_quantity": ("some", "a few", "many", "several", "etc", "and so on", "and more", "lots of"),
}
_COMPILED = {
    cat: [(p, re.compile(rf"(?<![\w-]){re.escape(p)}(?![\w-])")) for p in phrases]
    for cat, phrases in _PHRASES.items()
}
_TIMELINE_CONTEXT = re.compile(
    r"\b(deliver|delivery|turnaround|complete|completed|finish|finished|ready|launch|deadline|done|build it|"
    r"build this|within|by|ship|release|go live)\b"
)
_VISUAL_SIMPLE = re.compile(r"\bsimple\s+(design|look|layout|ui|interface|style|theme)\b")

_VISUAL_SUBJECT = {
    ProjectType.ECOMMERCE: "the online store",
    ProjectType.MOBILE_APP: "the app",
    ProjectType.WEB_APP: "the web application",
    ProjectType.WEBSITE: "the website",
    ProjectType.WEBSITE_WITH_LOGIN: "the website",
    ProjectType.DESIGN_BRANDING: "the design",
}
_VISUAL_REFS = {
    ProjectType.ECOMMERCE: "reference stores",
    ProjectType.MOBILE_APP: "reference apps",
}


def _find_category(text: str) -> tuple[str, str] | None:
    """First (category, matched phrase) found in `text`, in category priority order."""
    norm = normalise(text)
    if _VISUAL_SIMPLE.search(norm):
        return "visual_design", "simple"
    for category, patterns in _COMPILED.items():
        for phrase, pattern in patterns:
            if pattern.search(norm):
                return category, phrase
    return None


def classify(vague_term: str | None, quote_text: str, project_type: ProjectType) -> Ambiguity | None:
    """Decide what clarification a vague expression needs in this project. None if no rule applies."""
    # Context first: "simple design" is a visual-style question even if the model flagged just "simple".
    hit = ("visual_design", "simple") if _VISUAL_SIMPLE.search(normalise(quote_text)) else None
    hit = hit or (_find_category(vague_term) if vague_term else None)
    hit = hit or _find_category(quote_text)
    if hit is None:
        return None
    category, phrase = hit

    # "fast"/"quick" mean delivery speed next to delivery words, otherwise product performance.
    if category == "performance" and phrase in ("fast", "quick") and _TIMELINE_CONTEXT.search(normalise(quote_text)):
        category = "timeline"

    if category == "visual_design":
        subject = _VISUAL_SUBJECT.get(project_type, "the project")
        refs = _VISUAL_REFS.get(project_type, "reference websites")
        return Ambiguity(
            category,
            f"Preferred visual style (for example minimalist, premium or contemporary), {refs} and brand colours",
            f"Which visual style do you prefer for {subject} (for example minimalist, premium or contemporary), "
            f"and can you share {refs} or brand colours you like?",
            "the preferred visual style",
            Priority.MEDIUM,
            group="visual",
        )
    if category == "timeline":
        return Ambiguity(
            category,
            "Expected delivery date or project duration, and any fixed milestones",
            SCHEDULE_QUESTION,
            SCHEDULE_TOPIC,
            Priority.HIGH,
            group="schedule",
        )
    if category == "performance":
        if project_type == ProjectType.API_BACKEND:
            return Ambiguity(
                category,
                "Target response times and the request volume they must hold under",
                "What response time should the API achieve, and under what request volume?",
                "the target response times and request volume",
                Priority.MEDIUM,
            )
        return Ambiguity(
            category,
            "Target page-load or response time on typical devices and connections",
            "What load time or responsiveness do you expect (for example a page loading in under 2 seconds on a mobile connection)?",
            "the performance targets",
            Priority.MEDIUM,
        )
    if category == "usability":
        return Ambiguity(
            category,
            "Who the users are and what \u201ceasy to use\u201d means in measurable terms",
            "Who will use this, and what would make it feel easy for them (for example a task they must complete without help)?",
            "what \u201cuser-friendly\u201d means for your users",
            Priority.MEDIUM,
        )
    if category == "budget":
        return Ambiguity(
            category,
            "Budget or budget range",
            "What is your budget or budget range for this project?",
            "the budget",
            Priority.HIGH,
            group="budget",
        )
    if category == "quality":
        return Ambiguity(
            category,
            "Concrete standards that define the expected quality (browsers, performance, testing)",
            "Which concrete standards define the quality you expect (for example supported browsers, performance or testing)?",
            "the quality standards you expect",
            Priority.MEDIUM,
        )
    if category == "security":
        return Ambiguity(
            category,
            "Specific security requirements (login protection, data encryption, compliance)",
            "Which security requirements apply (for example login protection, data encryption or compliance rules)?",
            "the security requirements",
            Priority.MEDIUM,
        )
    if category == "scalability":
        return Ambiguity(
            category,
            "Expected number of users or traffic, now and in future",
            "How many users or how much traffic do you expect at launch and in the next year?",
            "the expected number of users",
            Priority.MEDIUM,
        )
    if category == "responsive":
        return Ambiguity(
            category,
            "Devices, screen sizes and browsers that must be supported",
            "Which devices, screen sizes and browsers must be supported?",
            "which devices and browsers to support",
            Priority.MEDIUM,
            group="devices",
        )
    if category == "flexibility":
        return Ambiguity(
            category,
            "Which parts must be configurable, and by whom",
            "Which parts need to be configurable or customisable, and who will do the configuring?",
            "what needs to be customisable",
            Priority.LOW,
        )
    if category == "scope_size":
        return Ambiguity(
            category,
            "What the \u201csimple\u201d version must include (pages, features, integrations)",
            "What exactly should the simple version include (pages, features, integrations)?",
            "what the first version should include",
            Priority.MEDIUM,
        )
    return Ambiguity(
        "scope_quantity",
        "The exact items or quantities behind the general wording",
        "Could you list the exact items or quantities instead of general wording such as \u201csome\u201d, \u201cmany\u201d or \u201cetc.\u201d?",
        "the exact items or quantities",
        Priority.MEDIUM,
    )
