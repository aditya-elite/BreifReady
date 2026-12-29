/** Downloads for the current scope and the test specifications. */
export function saveFile(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type: `${type};charset=utf-8` }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Spreadsheet apps run cells that start like a formula, so those are neutralised.
const cell = (value) => {
  let text = String(value ?? "");
  if (/^\s*[=+\-@]|^[\t\r\n]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
};
const csv = (rows) => rows.map((r) => r.map(cell).join(",")).join("\r\n");

export const scopeCsv = (scope) => csv([
  ["ID", "Requirement", "Status", "Changed after analysis", "Version", "Client evidence", "Deliverables", "Depends on", "Criteria", "Tests", "Outdated tests"],
  ...scope.rows.map((r) => [r.key, r.title, r.excluded ? "EXCLUDED BY CLIENT" : r.status, r.changed ? "yes" : "no", r.version, r.quotes.join(" | "), r.deliverables.join("; "), r.dependsOn.join("; "), r.criteria.join(" "), r.tests.join(" "), r.stale]),
]);

const live = (ws) => {
  const active = new Set(ws.requirements.filter((r) => !r.removed && r.status === "CONFIRMED" && !r.exclusion).map((r) => r.key));
  const keep = (x) => active.has(x.requirementKey) && x.review !== "rejected";
  return { criteria: ws.criteria.filter(keep), tests: ws.tests.filter(keep) };
};
const state = (x) => `${x.review}${x.stale ? ", outdated" : ""}`;

export const testsCsv = (ws) => csv([
  ["Test ID", "Requirement", "Criterion", "Category", "Scenario", "Preconditions", "Steps", "Expected", "Origin", "Review", "Outdated", "Result", "Notes"],
  ...live(ws).tests.map((t) => [t.id, t.requirementKey, t.criterionId, t.type, t.scenario, t.preconditions.join("; "), t.steps.join(" | "), t.expected, t.origin, t.review, t.stale ? "yes" : "no", t.run, t.notes || ""]),
]);

export const testsJson = (ws) => JSON.stringify({ format: "briefready-tests", ...live(ws) }, null, 2);

export function testPlan(ws) {
  const { criteria, tests } = live(ws);
  const lines = ["# Test plan", "", "These are specifications. A result is recorded only when a person enters it."];
  for (const r of ws.requirements.filter((x) => !x.removed)) {
    const mine = criteria.filter((c) => c.requirementKey === r.key);
    const cases = tests.filter((t) => t.requirementKey === r.key);
    if (!mine.length && !cases.length) continue;
    lines.push("", `## ${r.key} ${r.title}`, ...r.quotes.map((q) => `> ${q}`), "", "### Acceptance criteria", ...mine.map((c) => `- ${c.id} (${c.origin}, ${state(c)}): ${c.text}`));
    for (const t of cases) lines.push("", `### ${t.id} ${t.scenario}`, `Category: ${t.type}. Criterion: ${t.criterionId}. Review: ${state(t)}. Result: ${t.run.replace("_", " ")}.`, ...t.steps.map((s, i) => `${i + 1}. ${s}`), `Expected: ${t.expected}`, ...(t.notes ? [`Notes: ${t.notes}`] : []));
  }
  return lines.join("\n");
}

// Gherkin keywords start a line, so client text is kept on one line.
const line = (text) => String(text).replace(/\s+/g, " ").trim();

/** Only criteria that have Given, When and Then, and were not rewritten since, can be written as Gherkin. */
export function gherkin(ws) {
  const usable = live(ws).criteria.filter((c) => c.given && c.when && c.then && !c.edited);
  return ws.requirements.filter((r) => !r.removed && usable.some((c) => c.requirementKey === r.key)).map((r) => [
    `Feature: ${r.key} ${line(r.title)}`,
    ...usable.filter((c) => c.requirementKey === r.key).flatMap((c) => ["", `  @${c.id} @${c.review}${c.stale ? " @outdated" : ""}`, `  Scenario: ${c.id}`, `    Given ${line(c.given)}`, `    When ${line(c.when)}`, `    Then ${line(c.then)}`]),
  ].join("\n")).join("\n\n");
}
