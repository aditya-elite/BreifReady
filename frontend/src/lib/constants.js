export const MAX_CHARS = Number(import.meta.env?.VITE_MAX_CHARS) || 8000;
export const REQUEST_TIMEOUT_MS = Number(import.meta.env?.VITE_REQUEST_TIMEOUT_MS) || 75000;
export const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export const DISCLAIMER = "Draft for human review. Not a contract or a client-approved agreement.";
export const SAMPLE_BANNER = "Sample / demo data \u2014 not live AI analysis";
export const PRIVACY_NOTICE = "Do not paste passwords, API keys, or confidential client personal data.";
export const SUGGESTED_LABEL = "Suggested - requires client approval";

export const PROJECT_TYPES = [
  { value: "website", label: "Website" },
  { value: "website_with_login", label: "Website with login" },
  { value: "ecommerce", label: "E-commerce" },
  { value: "web_app", label: "Web application" },
  { value: "mobile_app", label: "Mobile app" },
  { value: "api_backend", label: "API / backend system" },
  { value: "design_branding", label: "Design / branding" },
  { value: "general_software", label: "General software" },
];

export const projectTypeLabel = (value) =>
  PROJECT_TYPES.find((t) => t.value === value)?.label ?? value;

export const PRIORITY_ORDER = { HIGH: 0, MEDIUM: 1, LOW: 2 };
