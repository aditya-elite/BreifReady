import { describe, expect, it } from "vitest";
import { addMessage, createWorkspace, decide, impactOf, mergeGenerated, undoDecision, updateItem } from "../lib/workspace.js";
import { currentScope } from "../lib/current.js";
import { gherkin, testPlan, testsCsv } from "../lib/exports.js";

const req = (id, title, status = "CONFIRMED") => ({ id, title, status, evidence: [{ quote: title, backend: { verified: true, matched_text: title } }] });
const response = {
  requirements: [req("R1", "Login"), req("R2", "Dashboard"), req("R3", "Reports")],
  deliverables: [{ item: "Login screen", requirement_id: "R1" }],
  questions: [],
  intelligence: { edges: [{ relation: "depends_on", source: "R2", target: "R1" }, { relation: "depends_on", source: "R3", target: "R2" }, { relation: "depends_on", source: "R1", target: "R3" }] },
};
const proposal = (extra) => ({ type: "removal", target_key: "R1", previous: "Login", previous_evidence: [], instruction: "no login", normalized: "Remove: login", confidence: "clear", ambiguities: [], values: [], topics: [], ...extra });
const generated = {
  criteria: [{ id: "AC-R1-1", requirement_key: "R1", text: "Works", measurable: true, origin: "suggested", evidence: ["Login"], given: "a user", when: "they sign in", then: "they get in" }],
  tests: [{ id: "TC-R1-1", requirement_key: "R1", criterion_id: "AC-R1-1", type: "positive", scenario: "=HYPERLINK(1)", preconditions: [], steps: ["a"], expected: "b", origin: "suggested", evidence: [] }],
  gaps: [],
};

describe("current scope", () => {
  it("walks dependencies once even with a cycle", () => {
    const impact = impactOf(createWorkspace(response), response, proposal());
    expect(impact.dependents.map((d) => d.key)).toEqual(["R2"]);
    expect(impact.indirect.map((d) => d.key)).toEqual(["R3"]);
  });

  it("changes only on approval and returns on undo", () => {
    let ws = addMessage(createWorkspace(response), "no login", "rules", [proposal()]);
    expect(currentScope(ws, response).counts).toMatchObject({ confirmed: 3, pending: 1, removed: 0 });
    ws = decide(ws, ws.proposals[0].id, "approved", { targetKey: "R1" });
    expect(currentScope(ws, response).counts).toMatchObject({ confirmed: 2, removed: 1 });
    expect(currentScope(ws, response).rows.find((r) => r.key === "R2").lostPrerequisite).toBe(true);
    ws = undoDecision(ws, ws.proposals[0].id);
    expect(currentScope(ws, response).counts).toMatchObject({ confirmed: 3, removed: 0 });
  });

  it("suggests, and labels, a deliverable for an added requirement", () => {
    let ws = addMessage(createWorkspace(response), "add blog", "rules", [proposal({ type: "addition", target_key: null, instruction: "add blog" })]);
    ws = decide(ws, ws.proposals[0].id, "approved", {});
    expect(currentScope(ws, response).rows.at(-1).deliverables[0]).toContain("not yet agreed");
  });

  it("flags a repeated instruction", () => {
    let ws = addMessage(createWorkspace(response), "m", "rules", [proposal()]);
    ws = addMessage(ws, "m", "rules", [proposal()]);
    expect(ws.proposals.map((p) => p.duplicate)).toEqual([false, true]);
  });
});

describe("test specifications", () => {
  it("clears a recorded result when the specification changes", () => {
    let ws = mergeGenerated(createWorkspace(response), generated, ["R1"]);
    ws = updateItem(ws, "tests", "TC-R1-1", { run: "passed" });
    ws = updateItem(ws, "criteria", "AC-R1-1", { text: "Different" });
    expect(ws.tests[0].run).toBe("not_run");
  });

  it("exports safely and drops removed requirements", () => {
    let ws = mergeGenerated(createWorkspace(response), generated, ["R1"]);
    expect(testsCsv(ws)).toContain(`"'=HYPERLINK(1)"`);
    expect(gherkin(ws)).toContain("Given a user");
    expect(testPlan(ws)).toContain("TC-R1-1");
    ws = addMessage(ws, "no login", "rules", [proposal()]);
    ws = decide(ws, ws.proposals[0].id, "approved", { targetKey: "R1" });
    expect(testPlan(ws)).not.toContain("TC-R1-1");
    expect(ws.tests).toHaveLength(1);
  });
});
