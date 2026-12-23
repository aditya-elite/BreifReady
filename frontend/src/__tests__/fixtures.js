import { SAMPLE_RESPONSE } from "../data/sampleResponse.js";

export const clone = (v) => JSON.parse(JSON.stringify(v));
export const liveResponse = () => clone(SAMPLE_RESPONSE);

/** Build a backend object for `quote` found in `text`, exactly as the backend would (UTF-16 offsets). */
export function backendFor(text, quote, extra = {}) {
  const start = text.indexOf(quote);
  return { verified: true, unit: "utf16", start, end: start + quote.length, matched_text: quote, multiple_matches: false, ...extra };
}

export function req(id, title, status, text, quotes, extra = {}) {
  return {
    id,
    title,
    status,
    evidence: status === "MISSING" ? null : quotes.map((q) => ({ quote: q, backend: backendFor(text, q) })),
    vague_term: null,
    clarification_needed: status === "UNCLEAR" ? "Please clarify" : null,
    why_relevant: status === "MISSING" ? "It matters" : null,
    source: status === "MISSING" ? "checklist" : null,
    verification_warning: null,
    demoted: false,
    is_contradiction: false,
    ...extra,
  };
}

export function jsonResponse(body, status = 200, headers = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

export const apiError = (code, message, status, headers) => jsonResponse({ error: { code, message } }, status, headers);
