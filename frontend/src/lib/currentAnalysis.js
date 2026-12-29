import { currentScope } from "./current.js";
import { traceRows } from "./traceability.js";

/** Current approved projection. Never manufacture new server verification offsets or links. */
export function currentAnalysis(workspace, response) {
  const scope = currentScope(workspace, response);
  const active = new Map(scope.rows.map(row => [row.key, row]));
  const register = new Map(workspace.requirements.filter(r => r.rid).map(r => [r.rid, r]));
  const original = new Map(traceRows(response).map(row => [row.id, row]));
  const edges = [], reviewLinks = [];
  for (const edge of response.intelligence?.edges || []) {
    if (edge.relation !== "depends_on") continue;
    const from = register.get(edge.source), to = register.get(edge.target);
    if (!from || !to || !active.has(from.key)) continue;
    if (!active.has(to.key) || from.changed || to.changed || !from.inLatest || !to.inLatest) {
      reviewLinks.push({ source: from.key, target: to.key, sourceTitle: from.title, targetTitle: to.title,
        reason: !active.has(to.key) ? "Prerequisite removed or no longer applicable" : "Original dependency needs revalidation after a scope change",
        inferred: Boolean(edge.inferred) });
    } else {
      edges.push({ ...edge, source: from.key, target: to.key });
    }
  }
  const graph = { nodes: scope.rows.map(r => ({id: r.key, kind: "requirement", label: r.title})), edges };
  const rows = scope.rows.map(row => {
    const item = workspace.requirements.find(r => r.key === row.key);
    const prior = item.rid ? original.get(item.rid) : null;
    const unchanged = Boolean(prior && !item.changed && item.inLatest);
    return {
      ...row,
      questions: [...new Set([...row.questions, ...workspace.gaps.filter(g=>g.requirement_key===row.key && g.question).map(g=>g.question)])],
      verification: unchanged ? prior.verification : item.changed ? "Reviewer-approved change; not re-verified by server" : "Prior register item; review against latest analysis",
      evidence: unchanged ? prior.evidence.map(e => ({ ...e, source: "original_analysis" })) :
        row.quotes.map(quote => ({quote, start: null, end: null, source: item.changed ? "reviewer_approved_client_quote" : "prior_register_quote"})),
      dependencies: edges.filter(e => e.source === row.key).map(e => ({id: e.target, inferred: Boolean(e.inferred)})),
      dependencyReviews: reviewLinks.filter(e => e.source === row.key),
      acceptance: workspace.criteria.filter(c => c.requirementKey === row.key && c.review !== "rejected").map(c => ({id:c.id, text:c.text, review:c.review, stale:Boolean(c.stale)})),
      testRecords: workspace.tests.filter(t => t.requirementKey === row.key && t.review !== "rejected").map(t => ({id:t.id, scenario:t.scenario, review:t.review, stale:Boolean(t.stale), run:t.run})),
    };
  });
  const constraints = (response.intelligence?.constraints || []).flatMap(c => {
    const item = register.get(c.requirement_id);
    return item && active.has(item.key) && !item.changed && item.inLatest ? [{...c, requirement_id:item.key}] : [];
  });
  const reasons = [...scope.reasons];
  if (reviewLinks.length) reasons.push(`${reviewLinks.length} original dependency link(s) require review.`);
  if (rows.some(r => r.verification.startsWith("Prior register"))) reasons.push("Some items are from a prior register and need review against the latest analysis.");
  return {scope, rows, graph, reviewLinks, constraints, reasons,
    readiness: !scope.counts.confirmed ? scope.readiness : reasons.length ? "Needs review before agreeing" : scope.readiness};
}

const cell = value => {
  let text = String(value ?? "");
  if (/^\s*[=+\-@]|^[\t\r\n]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
};
export function currentTraceCsv(rows) {
  return [
    ["ID","Requirement","Status","Verification","Source evidence (offsets only when valid)","Dependencies","Dependency reviews","Deliverables","Questions","Acceptance criteria","Tests"],
    ...rows.map(r => [r.key,r.title,r.excluded ? "EXCLUDED BY CLIENT" : r.status,r.verification,
      r.evidence.map(e => `${e.quote} (${e.source}${e.start == null ? "" : ` [${e.start},${e.end})`})`).join(" | "),
      r.dependencies.map(d => d.id + (d.inferred ? " (inferred)" : "")).join("; "),
      r.dependencyReviews.map(d => `${d.target}: ${d.reason}`).join("; "),r.deliverables.join("; "),r.questions.join("; "),
      r.acceptance.map(c => `${c.id} ${c.text} (${c.review}${c.stale ? ", outdated" : ""})`).join("; "),
      r.testRecords.map(t => `${t.id} ${t.scenario} (${t.review}${t.stale ? ", outdated" : ""})`).join("; ")])
  ].map(row => row.map(cell).join(",")).join("\r\n");
}
