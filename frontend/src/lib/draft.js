import { sortQuestions } from "./format.js";

let counter = 0;
export const uid = (prefix = "x") => `${prefix}-${Date.now().toString(36)}-${(counter += 1)}`;

/** Editable working copy of a verified response. The response itself is never mutated. */
export function draftFromResponse(response) {
  return {
    overview: response.brief.project_overview,
    originalOverview: response.brief.project_overview,
    evidence: response.requirements.map(r => ({ id: r.id, title: r.title, status: r.is_exclusion ? "EXCLUDED BY CLIENT" : r.status, quotes: (r.evidence || []).filter(e => e.backend?.verified).map(e => e.backend.matched_text || e.quote) })),
    scope: response.brief.confirmed_scope.map((text, i) => ({ id: uid("s"), text, originalText: text, requirementId: response.requirements.filter(r => r.status === "CONFIRMED")[i]?.id })),
    toBeConfirmed: response.brief.to_be_confirmed.map((text) => ({ id: uid("t"), text })),
    exclusions: response.requirements.filter((r) => r.is_exclusion).map((r) => ({ id: r.id, text: r.title })),
    conflicts: (response.brief.conflicts ?? []).map((text) => ({ id: uid("c"), text })),
    deliverables: response.deliverables.map((d) => ({
      id: d.id,
      text: d.item,
      originalText: d.item,
      originalTag: d.tag,
      tag: d.tag,
      requirementId: d.requirement_id,
      checked: false,
    })),
    questions: sortQuestions(response.questions).map((q) => ({
      id: q.id,
      text: q.text,
      priority: q.priority,
      topic: q.topic ?? null,
      requirementIds: q.requirement_ids,
    })),
  };
}

/** An imported draft is only used when it has the shape the editor expects. */
export const isDraft = (d) => Boolean(d) && typeof d.overview === "string" && typeof d.originalOverview === "string"
  && ["scope", "toBeConfirmed", "deliverables", "questions"].every((k) => Array.isArray(d[k]) && d[k].every((i) => i && typeof i.text === "string"))
  && d.questions.every((q) => Array.isArray(q.requirementIds)) && ["evidence", "conflicts", "exclusions"].every((k) => d[k] == null || Array.isArray(d[k]));

/** Shape used by the formatters (they accept plain strings or {text} items). */
export const verifiedScope = (i) => Boolean(i.requirementId && i.originalText === i.text);
export const verifiedDeliverable = (d) => d.tag === "confirmed" && d.originalTag === "confirmed" && Boolean(d.requirementId) && d.text === d.originalText;

export function toFormatDraft(draft) {
  return {
    overview: draft.overview === draft.originalOverview ? draft.overview : "[Human-edited draft; not source-verified] " + draft.overview,
    scope: draft.scope.filter(verifiedScope).map(i => i.text + " [" + i.requirementId + "]"),
    proposedScope: draft.scope.filter(i => !verifiedScope(i)).map(i => i.text),
    toBeConfirmed: draft.toBeConfirmed.map(i => i.text),
    conflicts: (draft.conflicts ?? []).map(i => i.text),
    exclusions: (draft.exclusions ?? []).map(i => i.text),
    evidence: draft.evidence || [],
    deliverables: draft.deliverables.map(d => ({
      text: d.text + (verifiedDeliverable(d) ? " [" + d.requirementId + "]" : ""),
      tag: verifiedDeliverable(d) ? "confirmed" : "suggested",
    })),
  };
}

/** True when the user changed anything relative to a fresh draft of `response`. */
export function isDirty(draft, response) {
  const base = draftFromResponse(response);
  const texts = (items) => items.map((i) => i.text);
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  return !(
    draft.overview === base.overview &&
    same(texts(draft.scope), texts(base.scope)) &&
    same(texts(draft.toBeConfirmed), texts(base.toBeConfirmed)) &&
    same(texts(draft.conflicts ?? []), texts(base.conflicts)) &&
    same(
      draft.deliverables.map((d) => `${d.text}|${d.tag}|${d.checked}`),
      base.deliverables.map((d) => `${d.text}|${d.tag}|${d.checked}`),
    ) &&
    same(
      draft.questions.map((q) => `${q.text}|${q.priority}`),
      base.questions.map((q) => `${q.text}|${q.priority}`),
    )
  );
}
