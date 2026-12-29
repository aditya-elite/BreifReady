import { DISCLAIMER, PRIORITY_ORDER, SUGGESTED_LABEL, projectTypeLabel } from "./constants.js";

const clean = (s) => String(s ?? "").trim();
const nonEmpty = (items) => items.map(clean).filter(Boolean);

export function sortQuestions(questions) {
  return questions
    .map((q, i) => ({ q, i }))
    .sort((a, b) => PRIORITY_ORDER[a.q.priority] - PRIORITY_ORDER[b.q.priority] || a.i - b.i)
    .map(({ q }) => q);
}

/** Clean, numbered, client-ready plain text. No ids, priorities or internal jargon. */
export function formatQuestions(questions) {
  return sortQuestions(questions)
    .map((q) => clean(q.text))
    .filter(Boolean)
    .map((text, i) => `${i + 1}. ${text}`)
    .join("\n");
}

function sections(draft) {
  const confirmed = draft.deliverables.filter((d) => d.tag === "confirmed");
  const suggested = draft.deliverables.filter((d) => d.tag === "suggested");
  return {
    overview: clean(draft.overview),
    scope: nonEmpty(draft.scope),
    proposedScope: nonEmpty(draft.proposedScope || []),
    evidence: (draft.evidence || []).map(r => `${r.id} [${r.status}] ${r.title}: ${r.quotes.length ? r.quotes.map(q => JSON.stringify(q)).join("; ") : "no verified quote"}`),
    constraints: (draft.intelligence?.constraints || []).map(c => `${c.requirement_id}: ${c.metric} ${c.comparator} ${c.canonical_value} ${c.canonical_unit}; source: "${c.quote}"`),
    decisions: (draft.intelligence?.requirements || []).filter(r=>!["required","excluded"].includes(r.disposition)).map(r=>`${r.requirement_id}: ${r.disposition.replaceAll("_"," ")}${r.condition_or_exception ? " – "+r.condition_or_exception:""}`),
    acceptance: (draft.intelligence?.requirements || []).filter(r=>r.acceptance_proposal).map(r=>`${r.requirement_id}: ${r.acceptance_proposal}`),
    dependencies: (draft.intelligence?.edges || []).filter(e=>e.relation==="depends_on").map(e=>`${e.source} depends on ${e.target} (${e.inferred ? "inferred, review required" : "stated by the client"}): ${e.rationale}`),
    tbc: nonEmpty(draft.toBeConfirmed),
    conflicts: nonEmpty(draft.conflicts ?? []),
    exclusions: nonEmpty(draft.exclusions ?? []),
    confirmedDeliverables: nonEmpty(confirmed.map((d) => d.text)),
    suggestedDeliverables: nonEmpty(suggested.map((d) => d.text)),
  };
}

export function formatBriefText(draft, projectType) {
  const s = sections(draft);
  const bullets = (items, empty) => (items.length ? items.map((i) => `- ${i}`).join("\n") : empty);
  return [
    "PROJECT BRIEF",
    ...(draft.analysisMode ? ["Analysis mode: "+(draft.analysisMode==="local_rules"?"Local rules (no AI; limited coverage)":draft.analysisMode==="sample"?"Scripted sample (not live AI)":"Provider analysis")] : []),
    `Project type: ${projectTypeLabel(projectType)}`,
    "",
    "OVERVIEW",
    s.overview || "(none)",
    "",
    "CONFIRMED SCOPE",
    bullets(s.scope, "(nothing confirmed yet)"),
    ...(s.proposedScope.length ? ["", "HUMAN PROPOSALS (NOT VERIFIED)", bullets(s.proposedScope, "")] : []),
    "",
    "TO BE CONFIRMED",
    bullets(s.tbc, "(nothing outstanding)"),
    "",
    ...(s.exclusions.length ? ["EXCLUDED BY THE CLIENT", bullets(s.exclusions, ""), ""] : []),
    ...(s.conflicts.length ? ["CONFLICTS IN THE REQUEST (client must resolve)", bullets(s.conflicts, ""), ""] : []),
    "DELIVERABLES",
    "Confirmed:",
    bullets(s.confirmedDeliverables, "(none)"),
    `${SUGGESTED_LABEL}:`,
    bullets(s.suggestedDeliverables, "(none)"),
    "",
    ...(s.evidence.length ? ["SOURCE EVIDENCE", bullets(s.evidence, ""), ""] : []),
    ...(s.constraints.length ? ["SOURCE QUANTITIES (review in context)", bullets(s.constraints, ""), ""] : []),
    ...(s.decisions.length ? ["SCOPE DECISIONS (not agreed)", bullets(s.decisions,""), ""] : []),
    ...(s.acceptance.length ? ["PROPOSED ACCEPTANCE TESTS (not approved)", bullets(s.acceptance,""), ""] : []),
    ...(s.dependencies.length ? ["DEPENDENCIES", bullets(s.dependencies,""), ""] : []),
    DISCLAIMER,
  ].join("\n");
}

export function formatBriefMarkdown(draft, projectType) {
  const s = sections(draft);
  const bullets = (items, empty) => (items.length ? items.map((i) => `- ${i}`).join("\n") : `_${empty}_`);
  return [
    "# Project brief",
    ...(draft.analysisMode ? ["**Analysis mode:** "+(draft.analysisMode==="local_rules"?"Local rules (no AI; limited coverage)":draft.analysisMode==="sample"?"Scripted sample (not live AI)":"Provider analysis")] : []),
    `**Project type:** ${projectTypeLabel(projectType)}`,
    "",
    "## Overview",
    s.overview || "_None_",
    "",
    "## Confirmed scope",
    bullets(s.scope, "Nothing confirmed yet"),
    ...(s.proposedScope.length ? ["", "## Human proposals (not verified)", bullets(s.proposedScope, "")] : []),
    "",
    "## To be confirmed",
    bullets(s.tbc, "Nothing outstanding"),
    "",
    ...(s.exclusions.length ? ["## Excluded by the client", bullets(s.exclusions, ""), ""] : []),
    ...(s.conflicts.length ? ["## Conflicts in the request", bullets(s.conflicts, ""), ""] : []),
    "## Deliverables",
    "### Confirmed",
    bullets(s.confirmedDeliverables, "None"),
    `### ${SUGGESTED_LABEL}`,
    bullets(s.suggestedDeliverables, "None"),
    "",
    ...(s.evidence.length ? ["## Source evidence", bullets(s.evidence, ""), ""] : []),
    ...(s.constraints.length ? ["## Source quantities (review in context)", bullets(s.constraints, ""), ""] : []),
    ...(s.decisions.length ? ["## Scope decisions (not agreed)", bullets(s.decisions,""), ""] : []),
    ...(s.acceptance.length ? ["## Proposed acceptance tests (not approved)", bullets(s.acceptance,""), ""] : []),
    ...(s.dependencies.length ? ["## Dependencies", bullets(s.dependencies,""), ""] : []),
    `> ${DISCLAIMER}`,
  ].join("\n");
}

const joinList = (items) =>
  items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

export const MESSAGE_GREETING = "Hi, thanks for sharing the project requirements.";

/**
 * Deterministic client message built ONLY from the (possibly edited) questions. No new content is
 * invented. "short" folds the question topics into one sentence; "detailed" lists the questions.
 * Never sent anywhere: the user copies it.
 */
export function formatClientMessage(questions, style = "short") {
  const sorted = sortQuestions(questions).filter((q) => clean(q.text));
  if (sorted.length === 0) return "";
  if (style === "detailed") {
    const lines = sorted.map((q, i) => `${i + 1}. ${clean(q.text)}`);
    return [
      `${MESSAGE_GREETING} Before starting development, could you please answer the following:`,
      "",
      ...lines,
      "",
      "Thanks, and happy to jump on a quick call if that is easier.",
    ].join("\n");
  }
  const topics = [];
  const others = [];
  for (const q of sorted) {
    const topic = clean(q.topic);
    if (topic) topics.push(topic);
    else others.push(clean(q.text));
  }
  const unique = [...new Set(topics)];
  const parts = [];
  if (unique.length) parts.push(`${MESSAGE_GREETING} Before starting development, could you please confirm ${joinList(unique)}?`);
  else parts.push(`${MESSAGE_GREETING} Before starting development, I have a few questions.`);
  if (others.length) parts.push(unique.length ? "I also have these questions:" : "", others.map((t, i) => `${i + 1}. ${t}`).join("\n"));
  return parts.filter(Boolean).join("\n\n") + "\n\nThanks!";
}
