import { retiredGaps } from "./current.js";

/**
 * The brief as it stands after approved changes. The analysis response and the stored draft are
 * never modified, so undoing an approval restores the previous view exactly.
 */
const touched = (ws) => (ws?.requirements || []).filter((r) => r.changed);

export function approvedView(draft, ws) {
  const items = touched(ws);
  if (!draft || !items.length) return { draft, applied: 0, marks: {}, affected: new Set() };

  const byRid = new Map(items.filter((r) => r.rid).map((r) => [r.rid, r]));
  const oldTitles = items.map((r) => r.versions[0].title.toLowerCase());
  const namesOld = (text) => oldTitles.some((t) => text.toLowerCase().startsWith(`${t}:`));
  const added = items.filter((r) => !r.removed && r.status === "CONFIRMED");
  const label = (r) => `${r.title} (approved change)`;

  const scope = [
    ...draft.scope.filter((i) => !byRid.has(i.requirementId)),
    ...added.map((r) => ({ id: `approved-${r.key}`, text: label(r), originalText: label(r), requirementId: r.key })),
  ];

  const deliverables = draft.deliverables.flatMap((d) => {
    const item = byRid.get(d.requirementId);
    if (!item) return [d];
    if (item.removed) return [];
    // A requirement approval is not approval of a suggested deliverable.
    const confirmed = d.originalTag === "confirmed" && d.tag === "confirmed" && d.text === d.originalText;
    const tag = confirmed ? "confirmed" : "suggested";
    const text = confirmed ? label(item) : `${item.title} (suggested deliverable, not yet agreed)`;
    return [{ ...d, text, originalText: text, tag, originalTag: tag, requirementId: item.key, checked: false }];
  });

  // A gap about something that was removed is no longer open, here as in the current scope.
  const retired = retiredGaps(ws);
  const gone = ws.requirements.filter((r) => r.rid && retired.has(r.key));
  const settled = new Set([...byRid.keys(), ...gone.map((r) => r.rid)]);
  const retiredLine = (text) => gone.some((r) => text.startsWith(`${r.title}:`));
  const questions = draft.questions.filter((q) => !(q.requirementIds.length && q.requirementIds.every((id) => settled.has(id))));

  const listed = new Set(draft.deliverables.map((d) => d.requirementId));
  for (const r of added.filter((r) => !r.rid || !listed.has(r.rid))) {
    const text = `${r.title} (suggested deliverable, not yet agreed)`;
    deliverables.push({ id: `approved-${r.key}`, text, originalText: text, tag: "suggested", originalTag: "suggested", requirementId: r.key, checked: false });
  }

  const evidence = [
    ...(draft.evidence || []).filter((e) => !settled.has(e.id)),
    ...items.map((r) => ({ id: r.key, title: r.title, status: r.removed ? "REMOVED BY APPROVED CHANGE" : r.status, quotes: r.quotes })),
  ];

  const untouchedOverview = draft.overview === draft.originalOverview;
  const current = scope.filter((i) => i.requirementId && i.text === i.originalText).map((i) => i.text.replace(" (approved change)", ""));
  const overview = `Updated after approved changes. Current confirmed scope: ${current.join(", ") || "nothing confirmed"}.`;

  const marks = Object.fromEntries([...byRid].map(([rid, r]) => [rid, r.removed ? "Removed by approved change" : `Changed by approval: ${r.title}`]));

  return {
    applied: items.length,
    marks,
    affected: new Set(byRid.keys()),
    draft: {
      ...draft,
      ...(untouchedOverview ? { overview, originalOverview: overview } : {}),
      scope,
      deliverables,
      questions,
      evidence,
      toBeConfirmed: draft.toBeConfirmed.filter((i) => !namesOld(i.text) && !retiredLine(i.text)),
      exclusions: (draft.exclusions || []).filter((i) => !byRid.has(i.id)),
      conflicts: (draft.conflicts || []).filter((i) => !namesOld(i.text)),
    },
  };
}

/** Drop analysis notes about requirements that an approved change has replaced or removed. */
export function approvedIntelligence(info, affected) {
  if (!info || !affected.size) return info;
  const keep = (id) => !affected.has(id);
  return {
    ...info,
    constraints: (info.constraints || []).filter((c) => keep(c.requirement_id)),
    requirements: (info.requirements || []).filter((r) => keep(r.requirement_id)),
    edges: (info.edges || []).filter((e) => keep(e.source) && keep(e.target)),
  };
}
