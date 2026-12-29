"""Deterministic acceptance criteria and functional test scenarios.

`origin` separates what the client stated from what is only suggested. Suggested items are never
requirements, and everything starts unapproved.
"""
from __future__ import annotations

from app.services.constraints import extract_constraints
from app.services.language import concepts_in, read_values

# concept -> (observable success condition, {test type: (scenario, steps, expected)})
_T: dict[str, tuple[str, dict[str, tuple[str, list[str], str]]]] = {
    "login": ("a registered user with valid credentials reaches their signed-in area", {
        "negative": ("Wrong password is rejected", ["Open the sign-in screen", "Enter a registered user with a wrong password", "Submit"], "Sign-in is refused, no session is created and the message does not reveal whether the account exists."),
        "validation": ("Empty sign-in fields", ["Open the sign-in screen", "Submit with empty fields"], "Each required field shows a clear message and nothing is sent."),
    }),
    "registration": ("a new user can create an account and then sign in with it", {
        "negative": ("Duplicate account", ["Register with an address that already has an account"], "A second account is not created and the user is told what to do."),
        "validation": ("Invalid registration details", ["Submit a malformed email and a missing required field"], "The invalid fields are identified and no account is created."),
    }),
    "payment": ("a successful payment is recorded exactly once and the payer sees a confirmation", {
        "negative": ("Declined payment", ["Start a payment", "Use a method that is declined"], "No order is marked paid and the payer can try again."),
        "error": ("Gateway unavailable or connection lost", ["Start a payment", "Interrupt the connection before the result returns"], "The payer is not charged twice and the order shows a pending or failed state."),
    }),
    "dashboard": ("an authorised administrator can open the dashboard and see current data", {
        "negative": ("Unauthorised access", ["Sign in as a non-administrator", "Open the dashboard address directly"], "Access is refused and no administrative data is shown."),
    }),
    "search": ("searching for an existing item returns it in the results", {
        "boundary": ("No results", ["Search for a term that matches nothing"], "An empty state explains that nothing matched."),
        "validation": ("Very long or special-character query", ["Enter a very long query with symbols", "Submit"], "The search handles it safely without an error page."),
    }),
    "contact": ("a submitted form reaches the agreed recipient and the sender sees a confirmation", {
        "validation": ("Missing or malformed fields", ["Leave a required field empty and enter a bad email", "Submit"], "The fields are identified and nothing is sent."),
        "error": ("Delivery fails", ["Submit while the delivery service is unavailable"], "The sender is told it failed and their input is kept."),
    }),
    "report": ("a report shows values that match the underlying records for the chosen period", {
        "boundary": ("Period with no data", ["Generate a report for a period without records"], "An empty report is shown without errors."),
    }),
    "catalogue": ("listed products show the agreed details and can be opened", {
        "boundary": ("Empty category", ["Open a category that has no products"], "An empty state is shown."),
    }),
    "cart": ("items added to the cart appear with the correct quantity and total", {
        "boundary": ("Zero quantity", ["Set an item quantity to zero"], "The item is removed or the change is rejected; the total stays correct."),
    }),
    "booking": ("a confirmed booking is saved and visible to both parties", {
        "negative": ("Already-booked slot", ["Try to book a slot that is taken"], "The booking is refused and other times are offered."),
    }),
    "notification": ("the intended recipient receives the notification after the triggering event", {
        "error": ("Delivery failure", ["Trigger a notification to an unreachable address"], "The failure is logged and does not block the user's action."),
    }),
    "tracking": ("the customer sees the current status of their own order", {
        "negative": ("Another customer's order", ["Sign in as one customer", "Open the tracking page of an order placed by someone else"], "The order details are not shown."),
        "validation": ("Unknown order number", ["Enter an order number that does not exist"], "A clear message says that no order was found."),
    }),
    "wishlist": ("a saved item is still listed after the user leaves and returns", {
        "boundary": ("Same item saved twice", ["Save an item that is already in the list"], "The item appears once."),
    }),
    "reviews": ("a submitted review appears with its item after any agreed moderation", {
        "validation": ("Empty review", ["Submit a review without text or rating"], "The missing part is identified and nothing is saved."),
    }),
    "gallery": ("every agreed image is shown and can be opened", {
        "error": ("Image fails to load", ["Block one image file", "Open the gallery"], "The rest of the gallery still works and the gap is not a broken page."),
    }),
    "chat": ("a message sent by a visitor reaches the agreed recipient", {
        "error": ("Nobody available", ["Send a message while no agent is online"], "The visitor is told what will happen next and the message is not lost."),
    }),
    "languages": ("every agreed page is shown in the chosen language", {
        "negative": ("Text without a translation", ["Switch language on a page with untranslated text"], "The agreed fallback is shown instead of an empty space or a code."),
    }),
    "approval": ("an item stays unpublished until an authorised person approves it", {
        "negative": ("Approval by someone without permission", ["Sign in without approval rights", "Try to approve an item"], "The approval is refused and the item stays pending."),
    }),
    "map": ("the map shows the agreed address", {
        "error": ("Map service unavailable", ["Block the map service", "Open the page"], "The address is still readable as text."),
    }),
    "blog": ("a published post appears in the list and can be opened", {
        "negative": ("Unpublished draft", ["Save a post as a draft", "Open its address as a visitor"], "The draft is not shown."),
    }),
}
_VAGUE = ("modern", "fast", "quick", "user-friendly", "easy", "simple", "secure", "good", "nice", "professional", "responsive", "scalable", "asap", "beautiful", "clean", "attractive")
_NON_FUNCTIONAL = {"budget", "deadline", "hosting"}
_COUNT_NOUNS = {"count_admins": "admin accounts", "count_users": "users", "count_products": "products", "count_branches": "branches", "count_languages": "languages", "count_photos": "images", "count_staff": "staff accounts"}
# concept -> (Given, When) for the success condition. Then is the condition itself.
_GW = {
    "login": ("a registered user is on the sign-in screen", "they submit valid credentials"),
    "registration": ("a visitor without an account", "they complete and submit registration"),
    "payment": ("a payer has something to pay for", "the payment succeeds"),
    "dashboard": ("an authorised administrator", "they open the dashboard"),
    "search": ("at least one matching item exists", "a user searches for it"),
    "contact": ("a visitor is on the contact form", "they submit valid details"),
    "report": ("records exist for a period", "a report is generated for that period"),
    "catalogue": ("products have been listed", "a visitor opens the catalogue"),
    "cart": ("a visitor is viewing products", "they add items to the cart"),
    "booking": ("an available slot exists", "a booking is confirmed"),
    "notification": ("a recipient can be reached", "the triggering event happens"),
    "tracking": ("a customer has placed an order", "they open its tracking page"),
    "wishlist": ("a signed-in user is viewing an item", "they save it and come back later"),
    "reviews": ("a customer is on the page of an item", "they submit a review"),
    "gallery": ("the agreed images have been added", "a visitor opens the gallery"),
    "chat": ("a visitor has the chat open", "they send a message"),
    "languages": ("a visitor is on any agreed page", "they choose another offered language"),
    "approval": ("an item is waiting for approval", "a visitor looks for it before anyone approves it"),
    "map": ("a visitor is on the page with the map", "the page finishes loading"),
    "blog": ("a post has been published", "a visitor opens the blog"),
}
_OPERATORS = {"eq": "equals", "le": "is at most", "lt": "is below", "ge": "is at least", "gt": "is above"}


def generate(requirements: list) -> dict:
    criteria, tests, gaps = [], [], []
    for req in requirements:
        text = " ".join([req.title, req.description or "", *req.evidence])
        concepts = concepts_in(req.title) or concepts_in(text)
        vague = [w for w in _VAGUE if w in text.lower()]
        constraints = [c for c in extract_constraints(" ".join(req.evidence) or req.title) if c.comparator in _OPERATORS]
        if vague:
            words = ", ".join(vague)
            gaps.append({"requirement_key": req.key, "kind": "ambiguous", "message": f"“{words}” is not measurable. Agree what would count as success.",
                         "question": f"You asked for “{words}” in “{req.title}”. What result would tell you this has been met?"})
        if concepts and set(concepts) <= _NON_FUNCTIONAL:
            gaps.append({"requirement_key": req.key, "kind": "not_testable", "message": "This is a commercial or planning term, so no functional test applies. Track it in the project plan."})
            continue

        def criterion(body: str, measurable: bool, origin: str, gwt: tuple[str, str, str] | None = None) -> str:
            cid = f"AC-{req.key}-{sum(c['requirement_key'] == req.key for c in criteria) + 1}"
            given, when, then = gwt or ("", "", "")
            criteria.append({"id": cid, "requirement_key": req.key, "text": body, "measurable": measurable, "origin": origin, "evidence": list(req.evidence),
                             "given": given, "when": when, "then": then})
            return cid

        def case(cid: str, kind: str, scenario: str, steps: list[str], expected: str, origin: str) -> None:
            tid = f"TC-{req.key}-{sum(t['requirement_key'] == req.key for t in tests) + 1}"
            tests.append({"id": tid, "requirement_key": req.key, "criterion_id": cid, "type": kind, "scenario": scenario,
                          "preconditions": ["The feature is deployed to a test environment", "Test data needed for this scenario exists"],
                          "steps": steps, "expected": expected, "origin": origin, "evidence": list(req.evidence)})

        template = next((_T[c] for c in concepts if c in _T), None)
        if template:
            condition, extra = template
            key = next(c for c in concepts if c in _T)
            cid = criterion(f"For “{req.title}”: {condition}.", True, "suggested", (*_GW[key], condition))
        else:
            extra = {}
            cid = criterion(f"“{req.title}” can be demonstrated and its visible result matches the client's wording.", False, "stated")
            gaps.append({"requirement_key": req.key, "kind": "no_success_condition", "message": "No measurable success condition is stated. Add one before approval."})
            key = None
        # The success condition comes from a template, so the scenario is a suggestion even though the feature was stated.
        steps = [f"Given {_GW[key][0]}", f"When {_GW[key][1]}"] if key else [f"Set up what is needed for “{req.title}”", "Carry out the main action as a typical user"]
        case(cid, "positive", f"{req.title}: normal use", steps, f"{condition[0].upper()}{condition[1:]}." if key else criteria[-1]["text"], "suggested" if key else "stated")

        for c in constraints:
            metric = c.metric.replace("_", " ")
            if c.metric in ("budget", "money", "fee_or_other_money"):
                continue
            limit = criterion(f"The measured {metric} {_OPERATORS[c.comparator]} {c.value} {c.unit}.", True, "stated")
            case(limit, "boundary", f"{metric} at the stated limit of {c.value} {c.unit}",
                 [f"Set up a test where {metric} is exactly {c.value} {c.unit}", "Run it", "Repeat just beyond the limit"],
                 f"At the limit the result follows “{metric} {_OPERATORS[c.comparator]} {c.value} {c.unit}”; beyond it the behaviour is defined and safe.", "stated")
        for v in read_values(" ".join(req.evidence)):
            if v["kind"] == "pages" and not any(c.metric == "page_count" for c in constraints):
                criterion(f"The delivered site has the stated number of pages ({v['raw']}).", True, "stated")
            noun = _COUNT_NOUNS.get(v["kind"])
            if noun and not any(c.metric == "user_count" for c in constraints):
                limit = criterion(f"The stated number is met: {v['value']} {noun}.", True, "stated")
                case(limit, "boundary", f"Exactly {v['value']} {noun}", [f"Add {v['value']} {noun}", "Check that all of them work", "Agree with the client what should happen with one more, then try it"],
                     f"All {v['value']} {noun} work. What happens beyond that number follows the agreed rule.", "stated")

        for kind, (scenario, steps, expected) in extra.items():
            case(cid, kind, scenario, steps, expected, "suggested")
        have = {t["type"] for t in tests if t["requirement_key"] == req.key}
        missing = [k for k in ("negative", "validation", "error") if k not in have]
        if missing:
            gaps.append({"requirement_key": req.key, "kind": "coverage", "message": f"No {', '.join(missing)} scenario yet. Add one if it matters for this item."})
    return {"criteria": criteria, "tests": tests, "gaps": gaps}
