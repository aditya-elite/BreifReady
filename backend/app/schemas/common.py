"""Shared enums and constants used by request, LLM-output and response schemas."""
from __future__ import annotations

import re
from enum import StrEnum

SCHEMA_VERSION = "1.1"

DISCLAIMER = "Draft for human review. Not a contract or a client-approved agreement."
DEMOTION_WARNING = "Unverified quote \u2014 demoted from Confirmed for human review"
SEMANTIC_WARNING = "Quote found, but it may not support this requirement \u2014 moved from Confirmed for human review"
UNVERIFIED_QUOTES_WARNING = "One or more quotes could not be verified in the original request"
SUGGESTED_LABEL = "Suggested - requires client approval"

REQUIREMENT_ID_RE = re.compile(r"^R[1-9]\d{0,3}$")
QUESTION_ID_RE = re.compile(r"^Q[1-9]\d{0,3}$")
DELIVERABLE_ID_RE = re.compile(r"^D[1-9]\d{0,3}$")


class Status(StrEnum):
    CONFIRMED = "CONFIRMED"
    UNCLEAR = "UNCLEAR"
    MISSING = "MISSING"


class Priority(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


PRIORITY_ORDER = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}


class DeliverableTag(StrEnum):
    CONFIRMED = "confirmed"
    SUGGESTED = "suggested"


class RequirementSource(StrEnum):
    CHECKLIST = "checklist"
    MODEL_SUGGESTED = "model_suggested"


class ProjectType(StrEnum):
    WEBSITE = "website"
    WEBSITE_WITH_LOGIN = "website_with_login"
    ECOMMERCE = "ecommerce"
    WEB_APP = "web_app"
    MOBILE_APP = "mobile_app"
    DESIGN_BRANDING = "design_branding"
    API_BACKEND = "api_backend"
    GENERAL_SOFTWARE = "general_software"


PROJECT_TYPE_LABELS: dict[ProjectType, str] = {
    ProjectType.WEBSITE: "Website",
    ProjectType.WEBSITE_WITH_LOGIN: "Website with login",
    ProjectType.ECOMMERCE: "E-commerce",
    ProjectType.WEB_APP: "Web application",
    ProjectType.MOBILE_APP: "Mobile app",
    ProjectType.DESIGN_BRANDING: "Design / branding",
    ProjectType.API_BACKEND: "API / backend system",
    ProjectType.GENERAL_SOFTWARE: "General software",
}


class SemanticSupport(StrEnum):
    """Conservative heuristic check that a verified quote actually supports the requirement.
    It is NOT a proof of meaning: it can only catch obvious mismatches."""

    SUPPORTED = "supported"
    WEAK = "weak"
    NOT_APPLICABLE = "not_applicable"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"  # every quote exists and the quote plausibly supports the item
    PARTIALLY_VERIFIED = "partially_verified"  # some quotes could not be found and were dropped/flagged
    NEEDS_REVIEW = "needs_review"  # demoted or semantically weak: a human must look at it
    UNVERIFIED = "unverified"  # none of the quotes could be found
    NOT_APPLICABLE = "not_applicable"  # MISSING items carry no evidence


class ErrorCode(StrEnum):
    INVALID_INPUT = "INVALID_INPUT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    INVALID_MODEL_OUTPUT = "INVALID_MODEL_OUTPUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"
