/**
 * The current approved scope, derived from the register on every render so it can never go stale.
 * The original analysis is the baseline and is never modified. Pending and rejected proposals
 * do not affect anything here.
 */
import { clarificationQuestion } from "./workspace.js";

// Topics used only to decide whether an open gap still has a reason to exist.
const TOPICS = [/payment|\bpay\b|gateway|refund|पेमेंट|भुगतान|பேமெண்ட்|பணம்/i, /log[\s-]?in|sign[\s-]?in|authentication|लॉगिन|உள்நுழை|லாகின்/i, /\badmin|dashboard|एडमिन|அட்மின்/i];
const CASH_ONLY = /cash[\s-]*on[\s-]*delivery|\bcod\b|कैश ऑन डिलीवरी|கேஷ் ஆன் டெலிவரி/i;

/** Open gaps about something that has since been removed, or a gateway once payment is cash on delivery only. */
export function retiredGaps(ws) {
  const retired = new Set();
  const stated = ws.requirements.filter((r) => !r.removed && r.status !== "MISSING");
  for (const gap of ws.requirements.filter((r) => !r.removed && r.status === "MISSING")) {
    for (const topic of TOPICS.filter((t) => t.test(gap.title))) {
      const dropped = ws.requirements.some((r) => r.removed && topic.test(r.title));
      if (dropped && !stated.some((r) => topic.test(r.title))) retired.add(gap.key);
    }
    if (/gateway/i.test(gap.title)) {
      const payment = stated.filter((r) => TOPICS[0].test(r.title));
      const latest = (r) => r.quotes.join(" ");
      if (payment.length && payment.every((r) => r.changed && CASH_ONLY.test(latest(r)) && !/online|upi|card|net ?banking/i.test(latest(r)))) retired.add(gap.key);
    }
  }
  return retired;
}

export function currentScope(ws, response) {
  const retired = retiredGaps(ws);
  const active = ws.requirements.filter((r) => !r.removed && !retired.has(r.key));
  const byRid = new Map(ws.requirements.filter((r) => r.rid).map((r) => [r.rid, r]));
  const edges = (response.intelligence?.edges || []).filter((e) => e.relation === "depends_on");
  const rows = active.map((r) => {
    // A reworded requirement no longer matches the deliverable and question written for the old text.
    const original = r.rid && !r.changed;
    const listed = original ? response.deliverables.filter((d) => d.requirement_id === r.rid).map((d) => d.item) : [];
    // The same wording as on the Brief and Deliverables tabs.
    if (r.rid && r.changed && r.status === "CONFIRMED") {
      const originals = response.deliverables.filter((d) => d.requirement_id === r.rid);
      if (originals.some((d) => d.tag === "confirmed")) listed.push(`${r.title} (approved change)`);
      if (originals.some((d) => d.tag !== "confirmed")) listed.push(`${r.title} (suggested deliverable, not yet agreed)`);
    }
    const suggested = !listed.length && r.changed && r.status === "CONFIRMED" ? [`${r.title} (suggested deliverable, not yet agreed)`] : [];
    const tests = ws.tests.filter((t) => t.requirementKey === r.key && t.review !== "rejected");
    return {
      key: r.key, title: r.title, status: r.status, excluded: Boolean(r.exclusion), changed: r.changed, version: r.versions.length, quotes: r.quotes,
      deliverables: [...listed, ...suggested],
      questions: original ? response.questions.filter((q) => q.requirement_ids.includes(r.rid)).map((q) => q.text) : [],
      dependsOn: edges.filter((e) => e.source === r.rid && !byRid.get(e.target)?.changed).map((e) => `${byRid.get(e.target)?.key || e.target}${e.inferred ? " (inferred)" : ""}`),
      lostPrerequisite: edges.some((e) => e.source === r.rid && byRid.get(e.target)?.removed),
      criteria: ws.criteria.filter((c) => c.requirementKey === r.key && c.review !== "rejected").map((c) => c.id),
      tests: tests.map((t) => t.id),
      stale: tests.filter((t) => t.stale).length,
    };
  });
  // A refusal is settled, so it is counted on its own and never as something still unclear.
  const count = (status) => rows.filter((r) => r.status === status && !r.excluded).length;
  const decisions = (d) => ws.proposals.filter((p) => p.decision === d).length;
  const counts = {
    confirmed: count("CONFIRMED"), unclear: count("UNCLEAR"), missing: count("MISSING"),
    excluded: rows.filter((r) => r.excluded).length,
    removed: ws.requirements.filter((r) => r.removed).length, changed: ws.requirements.filter((r) => r.changed).length,
    conflicts: active.filter((r) => r.rid && !r.changed && response.requirements.find((q) => q.id === r.rid)?.is_contradiction).length,
    pending: decisions("pending"), clarify: decisions("clarify"), rejected: decisions("rejected"),
    staleTests: rows.reduce((n, r) => n + r.stale, 0),
  };
  const reasons = [];
  if (counts.pending) reasons.push(`${counts.pending} proposed change(s) not decided.`);
  if (counts.clarify) reasons.push(`${counts.clarify} change(s) waiting for the client.`);
  if (counts.unclear) reasons.push(`${counts.unclear} requirement(s) unclear.`);
  if (counts.conflicts) reasons.push(`${counts.conflicts} contradiction(s) in the original request not resolved.`);
  if (counts.missing) reasons.push(`${counts.missing} decision(s) missing.`);
  if (counts.staleTests) reasons.push(`${counts.staleTests} test(s) outdated by a change.`);
  if (rows.some((r) => r.lostPrerequisite)) reasons.push("Something depends on a removed requirement.");
  const readiness = !counts.confirmed ? "Nothing confirmed yet" : reasons.length ? "Needs review before agreeing" : "Ready for human review; not client approval";
  // Questions from the analysis survive only while something they ask about is still open and unchanged.
  const rids = new Set(active.filter((r) => r.rid && !r.changed).map((r) => r.rid));
  const questions = [
    ...response.questions.filter((q) => !q.requirement_ids.length || q.requirement_ids.some((id) => rids.has(id))).map((q) => q.text),
    ...ws.gaps.filter((g) => g.question && active.some((r) => r.key === g.requirement_key)).map((g) => g.question),
    ...ws.proposals.filter((p) => p.decision === "clarify").map(clarificationQuestion),
  ];
  const notApplicable = ws.requirements.filter((r) => retired.has(r.key)).map((r) => `${r.key} ${r.title}`);
  const removed = ws.requirements.filter((r) => r.removed).map((r) => `${r.key} ${r.title}`);
  const known = new Set(ws.requirements.map((r) => r.rid).filter(Boolean));
  const otherDeliverables = response.deliverables.filter((d) => !known.has(d.requirement_id)).map((d) => d.item);
  return { otherDeliverables, rows, counts, readiness, reasons, questions: [...new Set(questions)], notApplicable, removed };
}

/** The approved scope as plain text, for copying or downloading. It never includes undecided changes. */
export function currentBrief(scope) {
  const part = (heading, items) => (items.length ? ["", `## ${heading}`, ...items.map((i) => `- ${i}`)] : []);
  const by = (status) => scope.rows.filter((r) => r.status === status && !r.excluded);
  const described = (r) => `${r.key} ${r.title}${r.changed && r.quotes.length ? ` (now: “${r.quotes.join("” “")}”)` : ""}`;
  return [
    "# Current project brief", "", `Status: ${scope.readiness}.`,
    ...part("Confirmed", by("CONFIRMED").map(described)),
    ...part("Unclear", by("UNCLEAR").filter((r) => !r.excluded).map(described)),
    ...part("Excluded by the client", scope.rows.filter((r) => r.excluded).map(described)),
    ...part("Not yet decided", by("MISSING").map(described)),
    ...part("Deliverables", scope.rows.flatMap((r) => r.deliverables)),
    ...part("Suggested deliverables not tied to a requirement", scope.otherDeliverables || []),
    ...part("Questions for the client", scope.questions),
    ...part("Removed from scope", scope.removed),
    ...(scope.counts.pending ? ["", `${scope.counts.pending} proposed change(s) are not decided and are not included.`] : []),
  ].join("\n");
}
