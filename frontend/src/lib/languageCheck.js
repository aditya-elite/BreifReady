/** Flags confirmed requirements that rest on tentative non-English wording. Never changes their status. */
const NON_ENGLISH = /[\u0900-\u097F\u0B80-\u0BFF]|\b(?:venum|venam|vendam|pannunga|pannanum|irukkanum|illa|chahiye|chahie|nahi|nahin|karo|karna|banao|banana|hai|hain)\b/i;

export const needsLanguageCheck = (text) => NON_ENGLISH.test(text);

export function languageWarnings(requirements, statements) {
  const unsure = statements.filter((s) => s.needs_clarification && s.language !== "english");
  const warnings = {};
  for (const r of requirements) {
    if (r.status !== "CONFIRMED") continue;
    const quotes = (r.evidence || []).filter((e) => e.backend?.verified).map((e) => e.backend.matched_text || e.quote);
    const hit = unsure.find((s) => quotes.some((q) => s.original.includes(q) || q.includes(s.original)));
    if (hit) warnings[r.id] = `Language check: “${hit.original}” may be tentative. Confirm with the client.`;
  }
  return warnings;
}
