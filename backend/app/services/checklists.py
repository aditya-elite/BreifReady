"""Fixed, project-type-specific checklists of decisions that normally matter, plus the vague-term
seed lexicon.

Design rules (so the checklist adds signal, not noise):

* CORE items are relevant to every project of that type. TRIGGERED items only apply when the request's
  wording makes them relevant (a "refund policy" question is pointless for a brochure site; a "payment
  gateway" question is not for a site that never mentions payments).
* A requirement only CLOSES a checklist decision if it actually settles it. "payment integration"
  does not say WHICH gateway, so the gateway stays MISSING; the optional `settled` pattern encodes what
  a settling statement looks like. UNCLEAR requirements always count as addressed (a question is asked).
* Items sharing a `group` are asked about in ONE question (delivery date + milestones, for example).
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.schemas.common import Priority, ProjectType, RequirementSource, Status
from app.schemas.response import Requirement
from app.services.ambiguity import SCHEDULE_QUESTION, SCHEDULE_TOPIC
from app.services.textnorm import normalise
from app.services.scope_safety import positive_trigger


@dataclass(frozen=True)
class ChecklistItem:
    key: str
    title: str
    why_relevant: str
    question: str
    topic: str  # noun phrase for the clarification message
    priority: Priority = Priority.MEDIUM
    group: str | None = None
    settled: re.Pattern[str] | None = None  # what a statement that SETTLES this decision looks like


@dataclass(frozen=True)
class Entry:
    item: ChecklistItem
    trigger: re.Pattern[str] | None = None  # None = core; otherwise only when the text matches

    def applies(self, norm_text: str) -> bool:
        return self.trigger is None or positive_trigger(norm_text, self.trigger)


def _re(p: str) -> re.Pattern[str]:
    return re.compile(p, re.I)


# ---------------------------------------------------------------------------
# Vague-term seed lexicon (hints for the model; ambiguity.py decides what each term means).
# ---------------------------------------------------------------------------
VAGUE_TERMS: tuple[str, ...] = (
    "modern", "simple", "clean", "professional", "user-friendly", "intuitive", "elegant",
    "sleek", "beautiful", "nice", "attractive", "creative", "unique", "premium", "high-quality",
    "fast", "quick", "quickly", "ASAP", "soon", "urgent", "urgently", "immediately",
    "affordable", "cheap", "reasonable", "low-cost", "flexible", "scalable", "secure",
    "robust", "responsive", "seamless", "lightweight", "standard", "basic", "minimal",
    "like Amazon", "like Zomato", "like Uber", "etc", "and so on", "some", "a few", "many",
)

# ---------------------------------------------------------------------------
# Item catalogue
# ---------------------------------------------------------------------------
_DATE_RE = _re(
    r"\b(\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*|"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+\d{1,2}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(/\d{2,4})?|"
    r"(in|within)\s+\w+\s+(day|week|month)s?|\d+\s*(day|week|month)s?|tomorrow|next\s+(week|month|monday|friday)|"
    r"by\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday|end\s+of))\b"
)
_PAGES_RE = _re(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|single|multiple)[\s-]+(\w+\s+)?pages?\b")
_GATEWAY_RE = _re(
    r"\b(stripe|paypal|razorpay|paytm|phonepe|upi|cash on delivery|cod|braintree|square|adyen|payu|ccavenue|"
    r"google pay|apple pay|bank transfer)\b"
)
_AUTH_RE = _re(r"\b(google|facebook|apple|github|social|otp|sso|oauth|saml|magic link|email and password|email/password|password)\b")
_ADMIN_RE = _re(r"\b(manage|products?|orders?|customers?|users?|reports?|inventory|content|analytics|bookings?)\b")
_PLATFORM_RE = _re(r"\b(android|ios|iphone|ipad|both platforms|cross[- ]platform|web|windows|mac|linux)\b")
_HOSTING_RE = _re(r"\b(aws|azure|gcp|vercel|netlify|heroku|render|digitalocean|godaddy|hostinger|bluehost|you will host|we will host|i will host)\b")

_ITEMS: dict[str, ChecklistItem] = {
    i.key: i
    for i in (
        ChecklistItem("purpose_audience", "Purpose and target audience",
                      "Defines what the project is for and who will use it, which drives every other decision.",
                      "What is the purpose of this project and who are the main users or audience?",
                      "the purpose and target users", Priority.LOW),
        ChecklistItem("pages", "Number and type of pages",
                      "Directly affects scope, effort and price.",
                      "How many pages or main sections are expected, and what should each contain?",
                      "the expected number of pages", Priority.HIGH, settled=_PAGES_RE),
        ChecklistItem("features", "Required features and functionality",
                      "Features such as forms, search, payments or a CMS change effort significantly.",
                      "Which specific features or functions must the project include?",
                      "the required features", Priority.HIGH),
        ChecklistItem("content", "Content and assets (text, images, logo)",
                      "Unclear content ownership is a common cause of delays.",
                      "Who will provide the text, images, logo and other content?",
                      "who will provide the content", Priority.MEDIUM),
        ChecklistItem("product_content", "Product content (descriptions, images, prices)",
                      "Product copy and photos usually take longer than the build itself, and someone must own them.",
                      "Who will provide the product descriptions, images and prices?",
                      "who will provide the product content", Priority.MEDIUM),
        ChecklistItem("design_references", "Design references and brand guidelines",
                      "Style words need concrete references to be testable.",
                      "Are there brand guidelines, colours or example websites/apps whose style should be followed?",
                      "any design references or brand colours", Priority.MEDIUM, group="visual"),
        ChecklistItem("responsive", "Responsive and device support",
                      "Supported devices and browsers change design and testing effort.",
                      "Which devices, screen sizes and browsers must be supported?",
                      "which devices and browsers to support", Priority.MEDIUM, group="devices"),
        ChecklistItem("deadline", "Delivery date",
                      "A real date or duration is needed to plan and quote.",
                      SCHEDULE_QUESTION, SCHEDULE_TOPIC, Priority.HIGH, group="schedule", settled=_DATE_RE),
        ChecklistItem("milestones", "Delivery milestones",
                      "Milestones define when parts are delivered and reviewed, and when payments are due.",
                      SCHEDULE_QUESTION, SCHEDULE_TOPIC, Priority.MEDIUM, group="schedule"),
        ChecklistItem("budget", "Budget",
                      "Budget bounds what can be delivered.",
                      "What is the budget or budget range for this project?",
                      "the budget", Priority.MEDIUM, group="budget"),
        ChecklistItem("hosting_domain", "Hosting and domain responsibility",
                      "Someone must decide who pays for and sets up hosting and the domain.",
                      "Who will provide and pay for hosting and the domain name?",
                      "who is responsible for hosting and the domain", Priority.MEDIUM, settled=_HOSTING_RE),
        ChecklistItem("acceptance_criteria", "Acceptance criteria (definition of done)",
                      "Without agreed acceptance criteria, completion can be disputed.",
                      "How will you decide the work is complete and accepted?",
                      "how the work will be accepted", Priority.MEDIUM),
        ChecklistItem("auth_methods", "Login and authentication method",
                      "Email/password, social login and SSO differ greatly in effort and security.",
                      "How should users sign in (email and password, social login, SSO, other)?",
                      "how users should sign in", Priority.MEDIUM, settled=_AUTH_RE),
        ChecklistItem("user_roles", "User roles and permissions",
                      "Roles determine which screens and actions each type of user can access.",
                      "Which user roles are needed and what can each role do?",
                      "the user roles and permissions", Priority.MEDIUM),
        ChecklistItem("product_catalog", "Product categories and catalogue size",
                      "Catalogue size and structure drive data entry and design effort.",
                      "How many products will be sold, and how are they organised (categories, variants)?",
                      "the product categories and catalogue size", Priority.HIGH),
        ChecklistItem("payments", "Payment methods and gateway",
                      "Payment providers have different fees, regions and integration work.",
                      "Which payment gateway and payment methods should be supported?",
                      "the payment gateway and methods", Priority.HIGH, settled=_GATEWAY_RE),
        ChecklistItem("shipping_tax", "Shipping, taxes and delivery",
                      "Shipping zones, taxes and delivery rules affect checkout design.",
                      "How should shipping, taxes and delivery be handled?",
                      "shipping and tax handling", Priority.MEDIUM),
        ChecklistItem("inventory_orders", "Inventory and order management",
                      "Stock tracking and order handling define the back-office workflow.",
                      "How should stock levels and incoming orders be tracked and fulfilled?",
                      "inventory and order management", Priority.MEDIUM),
        ChecklistItem("refund_policy", "Refund and return policy",
                      "Returns and refunds need both a policy and supporting screens.",
                      "What refund and return policy applies, and should it be handled in the system?",
                      "the refund and return policy", Priority.LOW),
        ChecklistItem("admin_management", "What the admin can manage",
                      "An \u201cadmin dashboard\u201d can mean anything from a product list to full reporting.",
                      "What should the admin be able to manage (products, orders, customers, reports)?",
                      "what the admin should be able to manage", Priority.MEDIUM, settled=_ADMIN_RE),
        ChecklistItem("integrations", "Integrations with other tools or services",
                      "Integrations change effort, cost and risk.",
                      "Which other tools or services must it connect to?",
                      "which other services it must integrate with", Priority.MEDIUM),
        ChecklistItem("tech_constraints", "Technology constraints and preferences",
                      "Required or forbidden technologies constrain the architecture.",
                      "Are there required technologies, existing systems or constraints to respect?",
                      "any technology constraints", Priority.LOW),
        ChecklistItem("hosting_deployment", "Hosting and deployment",
                      "Deployment target and ownership affect architecture and ongoing cost.",
                      "Where should it be hosted and deployed, and who will operate it afterwards?",
                      "where it will be hosted and who will deploy it", Priority.MEDIUM, settled=_HOSTING_RE),
        ChecklistItem("platforms", "Target platforms and devices",
                      "iOS, Android, web or desktop each need different work.",
                      "Which platforms or devices must be supported?",
                      "which platforms to support", Priority.HIGH, settled=_PLATFORM_RE),
        ChecklistItem("backend_data", "Backend, accounts and data storage",
                      "Whether the app needs a server, accounts or stored data changes scope.",
                      "Does the app need a backend, user accounts or stored data?",
                      "whether the app needs a backend and stored data", Priority.MEDIUM),
        ChecklistItem("permissions", "Device permissions",
                      "Camera, location or contacts access need user consent flows and store disclosures.",
                      "Which device permissions will the app need (camera, location, contacts, storage)?",
                      "which device permissions are needed", Priority.LOW),
        ChecklistItem("notifications", "Notifications",
                      "Push notifications need triggers, copy, scheduling and a delivery service.",
                      "Which notifications should users receive, and what triggers them?",
                      "which notifications are needed", Priority.LOW),
        ChecklistItem("app_store", "App store publishing",
                      "Store accounts, review and listing assets add work and lead time.",
                      "Who will handle app store accounts and publishing?",
                      "who will publish the app to the stores", Priority.MEDIUM),
        ChecklistItem("endpoints", "Endpoints and data model",
                      "The list of endpoints and the data they expose is the core of an API's scope.",
                      "Which endpoints or operations are needed, and what data do they handle?",
                      "the required endpoints and data", Priority.HIGH),
        ChecklistItem("expected_traffic", "Expected traffic and scale",
                      "Traffic determines architecture, hosting size and cost.",
                      "How many requests or users do you expect at launch and later?",
                      "the expected traffic", Priority.MEDIUM),
        ChecklistItem("performance_targets", "Performance requirements",
                      "Latency and throughput targets change design choices and testing.",
                      "What response time and throughput must it achieve?",
                      "the performance requirements", Priority.MEDIUM),
        ChecklistItem("api_docs", "API documentation",
                      "Consumers need docs; someone must decide format and ownership.",
                      "What API documentation is expected (for example OpenAPI/Swagger)?",
                      "what API documentation is expected", Priority.MEDIUM),
        ChecklistItem("security", "Security requirements",
                      "Authentication, data protection and compliance needs shape the design.",
                      "Which security or compliance requirements apply?",
                      "the security requirements", Priority.MEDIUM),
        ChecklistItem("deployment", "Deployment and environment",
                      "The target environment determines build and release work.",
                      "Where will it run (cloud, on-premises, device) and who deploys it?",
                      "where it will run and who deploys it", Priority.MEDIUM, settled=_HOSTING_RE),
        ChecklistItem("deliverable_formats", "Deliverable files and formats",
                      "Designers need to know exactly which files and formats to hand over.",
                      "Which final files and formats are expected (for example SVG, PNG, PDF, source files)?",
                      "which final files and formats are expected", Priority.HIGH),
        ChecklistItem("brand_assets", "Existing brand assets",
                      "Existing logos, fonts and colours must be reused or replaced deliberately.",
                      "Are there existing logos, fonts, colours or brand guidelines to build on?",
                      "any existing brand assets", Priority.MEDIUM),
        ChecklistItem("style_references", "Style references and mood",
                      "Subjective style words need examples to be actionable.",
                      "Can you share examples or references for the style you want?",
                      "style references", Priority.HIGH, group="visual"),
        ChecklistItem("revisions", "Number of revision rounds",
                      "Unlimited revisions are a major source of scope creep.",
                      "How many rounds of revisions are included?",
                      "the number of revision rounds", Priority.MEDIUM),
        ChecklistItem("usage_rights", "Usage rights and ownership",
                      "Ownership and licensing of the final work should be agreed up front.",
                      "Who owns the final work and where may it be used?",
                      "who owns the final work", Priority.LOW),
    )
}


def _core(*keys: str) -> tuple[Entry, ...]:
    return tuple(Entry(_ITEMS[k]) for k in keys)


def _when(key: str, pattern: str) -> Entry:
    return Entry(_ITEMS[key], _re(pattern))


_PAY = r"\b(pay|payment|payments|checkout|donat\w*|subscription|billing|purchase|buy|invoice)\b"
_ADMIN = r"\b(admin|administrator|dashboard|manage|cms|back[- ]?office)\b"
_AUTH = r"\b(login|log[- ]in|sign[- ]in|sign[- ]up|account|accounts|register|registration|membership|authentication)\b"
_INTEG = r"\b((?<!payment )integrat\w*|third[- ]party|crm|erp|api|sync|webhook|whatsapp|zapier|mailchimp)\b"
_ROLES = r"\b(admin|role|roles|permission|permissions|staff|manager|vendor|member|customer|customers|teacher|student)\b"

_WEBSITE_CORE = (
    "pages", "content", "design_references", "responsive", "hosting_domain", "acceptance_criteria",
    "deadline", "milestones", "budget",
)

CHECKLISTS: dict[ProjectType, tuple[Entry, ...]] = {
    ProjectType.WEBSITE: (
        _core("purpose_audience", *_WEBSITE_CORE)
        + (_when("auth_methods", _AUTH), _when("payments", _PAY), _when("admin_management", _ADMIN),
           _when("integrations", _INTEG))
    ),
    ProjectType.WEBSITE_WITH_LOGIN: (
        _core("purpose_audience", "pages", "auth_methods", "content", "design_references", "responsive",
              "hosting_domain", "acceptance_criteria", "deadline", "milestones", "budget")
        + (_when("user_roles", _ROLES), _when("payments", _PAY), _when("admin_management", _ADMIN),
           _when("integrations", _INTEG))
    ),
    ProjectType.ECOMMERCE: (
        _core("product_catalog", "product_content", "payments", "shipping_tax", "inventory_orders", "refund_policy",
              "design_references", "hosting_domain", "acceptance_criteria", "deadline", "milestones", "budget")
        + (_when("auth_methods", _AUTH), _when("admin_management", _ADMIN), _when("integrations", _INTEG),
           _when("responsive", r"\b(mobile|responsive|tablet|devices?)\b"))
    ),
    ProjectType.WEB_APP: (
        _core("purpose_audience", "features", "user_roles", "tech_constraints", "design_references",
              "hosting_deployment", "acceptance_criteria", "deadline", "milestones", "budget")
        + (_when("auth_methods", _AUTH), _when("integrations", _INTEG), _when("security", r"\b(secure|security|gdpr|compliance|encrypt\w*|privacy)\b"),
           _when("payments", _PAY), _when("admin_management", _ADMIN))
    ),
    ProjectType.MOBILE_APP: (
        _core("purpose_audience", "platforms", "features", "auth_methods", "backend_data", "design_references",
              "app_store", "acceptance_criteria", "deadline", "milestones", "budget")
        + (_when("permissions", r"\b(camera|location|gps|contacts|photos?|microphone|bluetooth|storage|permissions?)\b"),
           _when("notifications", r"\b(notif\w*|push|alerts?|remind\w*)\b"), _when("payments", _PAY),
           _when("integrations", _INTEG))
    ),
    ProjectType.DESIGN_BRANDING: _core(
        "purpose_audience", "deliverable_formats", "brand_assets", "style_references", "revisions",
        "usage_rights", "deadline", "budget", "acceptance_criteria",
    ),
    ProjectType.API_BACKEND: _core(
        "purpose_audience", "endpoints", "auth_methods", "integrations", "expected_traffic", "performance_targets",
        "deployment", "api_docs", "security", "tech_constraints", "acceptance_criteria", "deadline", "milestones", "budget",
    ),
    ProjectType.GENERAL_SOFTWARE: (
        _core("purpose_audience", "features", "user_roles", "platforms", "security", "integrations", "deployment",
              "tech_constraints", "acceptance_criteria", "deadline", "milestones", "budget")
    ),
}


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------
def checklist_for(project_type: ProjectType) -> tuple[ChecklistItem, ...]:
    """All items for a type (core and triggered)."""
    return tuple(e.item for e in CHECKLISTS[project_type])


def checklist_keys(project_type: ProjectType) -> frozenset[str]:
    return frozenset(e.item.key for e in CHECKLISTS[project_type])


def checklist_item(project_type: ProjectType, key: str | None) -> ChecklistItem | None:
    if key is None:
        return None
    for e in CHECKLISTS[project_type]:
        if e.item.key == key:
            return e.item
    return None


def applicable_items(project_type: ProjectType, text: str | None) -> list[ChecklistItem]:
    """Items relevant to this request: all core items plus triggered ones whose wording appears.
    With text=None every item is returned (used for validation and prompts)."""
    if text is None:
        return list(checklist_for(project_type))
    norm = normalise(text)
    return [e.item for e in CHECKLISTS[project_type] if e.applies(norm)]


def uncovered_items(
    project_type: ProjectType, covered_keys: Iterable[str], text: str | None = None
) -> list[ChecklistItem]:
    covered = set(covered_keys)
    return [i for i in applicable_items(project_type, text) if i.key not in covered]


def item_for_key(key: str) -> ChecklistItem | None:
    return _ITEMS.get(key)


def _covers(req: Requirement, item: ChecklistItem) -> bool:
    """Does `req` actually close the checklist decision `item`?"""
    if req.status != Status.CONFIRMED:
        return True  # UNCLEAR: a question is asked about it; MISSING: it already is the gap
    if item.settled is None:
        return True
    quotes = " ".join(e.quote for e in (req.evidence or []) if e.backend.verified)
    return bool(item.settled.search(normalise(quotes)))


def reconcile_checklist(
    project_type: ProjectType,
    requirements: list[Requirement],
    key_by_req_id: dict[str, str | None],
    text: str | None = None,
) -> tuple[list[Requirement], dict[str, str], dict[str, ChecklistItem]]:
    """Guarantee every RELEVANT checklist decision is closed by a requirement or surfaced as MISSING.

    * A requirement closes a decision only if it settles it (see `_covers`).
    * Duplicate MISSING items for the same checklist key collapse into the first one.
    * Uncovered, applicable items are appended as MISSING with source="checklist".

    Returns ``(requirements, id_remap, checklist_by_req_id)``; `id_remap` maps dropped duplicate ids to the
    id that was kept, and `checklist_by_req_id` maps requirement ids to the checklist item they address.
    """
    known = checklist_keys(project_type)
    relevant = {item.key for item in applicable_items(project_type, text)}
    result: list[Requirement] = []
    id_remap: dict[str, str] = {}
    kept_missing_by_key: dict[str, str] = {}
    covered: set[str] = set()
    checklist_by_req: dict[str, ChecklistItem] = {}

    for req in requirements:
        key = key_by_req_id.get(req.id)
        if req.status == Status.MISSING and key in known and key not in relevant:
            continue
        if key in known:
            item = _ITEMS[key]
            if req.status == Status.MISSING and key in kept_missing_by_key:
                id_remap[req.id] = kept_missing_by_key[key]
                continue
            if _covers(req, item):
                covered.add(key)
                checklist_by_req[req.id] = item
                if req.status == Status.MISSING:
                    kept_missing_by_key[key] = req.id
        result.append(req)

    used = [int(r.id[1:]) for r in result] + [int(old[1:]) for old in id_remap]
    next_n = (max(used) if used else 0) + 1
    for item in uncovered_items(project_type, covered, text):
        rid = f"R{next_n}"
        next_n += 1
        result.append(
            Requirement(
                id=rid,
                title=item.title,
                status=Status.MISSING,
                evidence=None,
                why_relevant=item.why_relevant,
                source=RequirementSource.CHECKLIST,
                reason="A standard decision for this type of project that the request does not state.",
            )
        )
        checklist_by_req[rid] = item
    return result, id_remap, checklist_by_req


def checklist_prompt_block(project_type: ProjectType | None = None) -> str:
    """Render checklists as prompt text. With no type, render all types (the model infers the type
    first and then uses the matching list)."""
    types = [project_type] if project_type else list(CHECKLISTS)
    blocks = []
    for pt in types:
        lines = [f"[{pt.value}]"]
        for e in CHECKLISTS[pt]:
            lines.append(f"  - {e.item.key}: {e.item.title}" + ("" if e.trigger is None else "  (only if relevant)"))
        blocks.append("\n".join(lines))
    return "\n".join(blocks)
