/**
 * The current approved scope, derived from the register on every render so it can never go stale.
 * The original analysis is the baseline and is never modified. Pending and rejected proposals
 * do not affect anything here.
 */
export function currentScope(ws, response) {
  const active = ws.requirements.filter((r) => !r.removed);
  const byRid = new Map(ws.requirements.filter((r) => r.rid).map((r) => [r.rid, r]));
  const edges = (response.intelligence?.edges || []).filter((e) => e.relation === "depends_on");
  const rows = active.map((r) => {
    // A reworded requirement no longer matches the deliverable and question written for the old text.
    const original = r.rid && !r.changed;
    const listed = original ? response.deliverables.filter((d) => d.requirement_id === r.rid).map((d) => d.item) : [];
    const suggested = !listed.length && r.changed && r.status === "CONFIRMED" ? [`${r.title} (suggested deliverable, not yet agreed)`] : [];
    const tests = ws.tests.filter((t) => t.requirementKey === r.key && t.review !== "rejected");
    return {
      key: r.key, title: r.title, status: r.status, changed: r.changed, version: r.versions.length, quotes: r.quotes,
      deliverables: [...listed, ...suggested],
      questions: original ? response.questions.filter((q) => q.requirement_ids.includes(r.rid)).map((q) => q.text) : [],
      dependsOn: edges.filter((e) => e.source === r.rid && !byRid.get(e.target)?.changed).map((e) => `${byRid.get(e.target)?.key || e.target}${e.inferred ? " (inferred)" : ""}`),
      lostPrerequisite: edges.some((e) => e.source === r.rid && byRid.get(e.target)?.removed),
      criteria: ws.criteria.filter((c) => c.requirementKey === r.key && c.review !== "rejected").map((c) => c.id),
      tests: tests.map((t) => t.id),
      stale: tests.filter((t) => t.stale).length,
    };
  });
  const count = (status) => rows.filter((r) => r.status === status).length;
  const decisions = (d) => ws.proposals.filter((p) => p.decision === d).length;
  const counts = {
    confirmed: count("CONFIRMED"), unclear: count("UNCLEAR"), missing: count("MISSING"),
    removed: ws.requirements.filter((r) => r.removed).length, changed: ws.requirements.filter((r) => r.changed).length,
    pending: decisions("pending"), clarify: decisions("clarify"), rejected: decisions("rejected"),
    staleTests: rows.reduce((n, r) => n + r.stale, 0),
  };
  const reasons = [];
  if (counts.pending) reasons.push(`${counts.pending} proposed change(s) not decided.`);
  if (counts.clarify) reasons.push(`${counts.clarify} change(s) waiting for the client.`);
  if (counts.unclear) reasons.push(`${counts.unclear} requirement(s) unclear.`);
  if (counts.missing) reasons.push(`${counts.missing} decision(s) missing.`);
  if (counts.staleTests) reasons.push(`${counts.staleTests} test(s) outdated by a change.`);
  if (rows.some((r) => r.lostPrerequisite)) reasons.push("Something depends on a removed requirement.");
  const readiness = !counts.confirmed ? "Nothing confirmed yet" : reasons.length ? "Needs review before agreeing" : "Ready for human review; not client approval";
  return { rows, counts, readiness, reasons };
}
