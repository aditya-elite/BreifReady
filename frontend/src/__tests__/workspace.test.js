import { describe, expect, it, beforeEach } from "vitest";
import { activeRequirements, addMessage, appendix, coverage, createWorkspace, decide, impactOf, mergeGenerated, syncWorkspace, updateItem } from "../lib/workspace.js";
import { deleteProject, listProjects, makeProject, parseProject, saveProject } from "../lib/projects.js";
import { SAMPLE_RESPONSE, SAMPLE_TEXT } from "../data/sampleResponse.js";

const proposal = (over = {}) => ({ type: "removal", target_key: "R3", previous: "Admin dashboard", previous_evidence: [], instruction: "remove it", normalized: "Remove", values: [], topics: [], confidence: "clear", ambiguities: [], language: "english", ...over });
const withProposal = (over) => addMessage(createWorkspace(SAMPLE_RESPONSE), "remove it", "rules", [proposal(over)]);
const generated = {
  criteria: [{ id: "AC-R3-1", requirement_key: "R3", text: "c", measurable: true, origin: "stated", evidence: ["admin dashboard"] }],
  tests: [{ id: "TC-R3-1", requirement_key: "R3", criterion_id: "AC-R3-1", type: "positive", scenario: "s", preconditions: [], steps: ["a"], expected: "e", origin: "stated", evidence: [] }],
  gaps: [],
};

describe("change approval", () => {
  it("changes nothing until approved, and keeps history", () => {
    const ws = withProposal();
    expect(activeRequirements(ws).some((r) => r.key === "R3")).toBe(true);
    const id = ws.proposals[0].id;
    expect(decide(ws, id, "rejected").requirements).toEqual(ws.requirements);
    const approved = decide(ws, id, "approved");
    const r3 = approved.requirements.find((r) => r.key === "R3");
    expect(r3.removed).toBe(true);
    expect(r3.versions).toHaveLength(2);
    expect(appendix(approved)).toContain("R3 removal");
  });

  it("blocks approval of uncertain or untargeted proposals", () => {
    const unsure = withProposal({ confidence: "uncertain" });
    expect(decide(unsure, unsure.proposals[0].id, "approved")).toBe(unsure);
    expect(decide(unsure, unsure.proposals[0].id, "approved", { meaningConfirmed: true })).not.toBe(unsure);
    const lost = withProposal({ target_key: null });
    expect(decide(lost, lost.proposals[0].id, "approved")).toBe(lost);
  });

  it("lets the reviewer correct the detected type and records both", () => {
    const ws = withProposal({ type: "unclassified" });
    const id = ws.proposals[0].id;
    expect(decide(ws, id, "approved")).toBe(ws);
    const next = decide(ws, id, "approved", { type: "removal" });
    expect(next.proposals[0]).toMatchObject({ type: "removal", detectedType: "unclassified" });
    expect(next.requirements.find((r) => r.key === "R3").removed).toBe(true);
  });

  it("adds a new requirement with the next id", () => {
    const ws = withProposal({ type: "addition", target_key: null });
    const before = ws.requirements.length;
    const next = decide(ws, ws.proposals[0].id, "approved", { wording: "Chat" });
    expect(next.requirements).toHaveLength(before + 1);
    expect(next.requirements.at(-1)).toMatchObject({ key: `R${before + 1}`, title: "Chat", quotes: ["remove it"] });
  });

  it("marks downstream criteria and tests outdated", () => {
    let ws = mergeGenerated(withProposal({ type: "modification" }), generated, ["R3"]);
    ws = updateItem(ws, "tests", "TC-R3-1", { review: "approved" });
    expect(coverage(ws).find((r) => r.key === "R3").state).toBe("covered");
    expect(impactOf(ws, SAMPLE_RESPONSE, ws.proposals[0]).tasks).toEqual(["AC-R3-1", "TC-R3-1"]);
    ws = decide(ws, ws.proposals[0].id, "approved", { wording: "Reports dashboard" });
    expect(ws.tests[0]).toMatchObject({ stale: true, review: "pending" });
  });

  it("flags budget and deadline effects without estimating them", () => {
    const impact = impactOf(createWorkspace(SAMPLE_RESPONSE), SAMPLE_RESPONSE, proposal({ type: "addition", values: [{ kind: "money" }, { kind: "date" }] }));
    expect(impact.flags.join(" ")).toMatch(/Budget.*deadline.*Scope expands/);
  });
});

describe("tests and sync", () => {
  it("keeps edited work when regenerating and never duplicates", () => {
    let ws = mergeGenerated(createWorkspace(SAMPLE_RESPONSE), generated, ["R3"]);
    ws = updateItem(ws, "criteria", "AC-R3-1", { text: "my wording" });
    ws = mergeGenerated(ws, generated, ["R3"]);
    expect(ws.criteria.map((c) => c.text)).toEqual(["my wording"]);
    expect(ws.tests).toHaveLength(1);
  });

  it("does not overwrite an approved change when a new analysis arrives", () => {
    let ws = withProposal({ type: "modification" });
    ws = decide(ws, ws.proposals[0].id, "approved", { wording: "Reports dashboard" });
    const synced = syncWorkspace(ws, SAMPLE_RESPONSE);
    expect(synced.requirements.find((r) => r.key === "R3").title).toBe("Reports dashboard");
  });
});

describe("saved projects", () => {
  beforeEach(() => localStorage.clear());
  const project = () => makeProject({ response: SAMPLE_RESPONSE, text: SAMPLE_TEXT, isSample: true }, createWorkspace(SAMPLE_RESPONSE), null, []);

  it("round-trips and deletes", () => {
    const saved = project();
    expect(saveProject(saved)).toBe(true);
    expect(saveProject(saved)).toBe(true);
    expect(listProjects()).toHaveLength(1);
    deleteProject(saved.workspace.id);
    expect(listProjects()).toEqual([]);
  });

  it("rejects foreign or damaged files and survives corrupt storage", () => {
    expect(() => parseProject({ hello: 1 })).toThrow();
    expect(() => parseProject({ ...project(), result: { text: "x", response: {} } })).toThrow();
    localStorage.setItem("briefready.projects.v1", "{broken");
    expect(listProjects()).toEqual([]);
  });
});
