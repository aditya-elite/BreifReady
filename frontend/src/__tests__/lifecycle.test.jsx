import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { generateTests, reconcileMessage } from "../api/workspace.js";
import { ErrorBanner } from "../components/ErrorBanner.jsx";
import { nextStep } from "../components/NextStep.jsx";
import { currentBrief, currentScope } from "../lib/current.js";
import { draftFromResponse } from "../lib/draft.js";
import { approvedView } from "../lib/effective.js";
import { scopeCsv, testsCsv } from "../lib/exports.js";
import { makeProject, parseProject } from "../lib/projects.js";
import { additionTitle, addMessage, approvalWarnings, archivedTests, createWorkspace, decide, impactOf, mergeGenerated, splitProposal, testableRequirements, undoDecision, updateItem } from "../lib/workspace.js";
import { SAMPLE_RESPONSE, SAMPLE_TEXT } from "../data/sampleResponse.js";

const req = (id, title, over = {}) => ({ id, title, status: "CONFIRMED", evidence: [{ quote: title, backend: { verified: true, matched_text: title } }], ...over });
const response = {
  requirements: [req("R1", "login"), req("R2", "payment"), req("R3", "Budget ₹50,000"), req("R4", "no mobile app", { status: "UNCLEAR", is_exclusion: true })],
  deliverables: [{ item: "payment", requirement_id: "R2" }], questions: [],
  intelligence: { edges: [{ relation: "depends_on", source: "R2", target: "R1", inferred: false }, { relation: "depends_on", source: "R3", target: "R1", inferred: true }] },
};
const change = (over = {}) => ({ type: "modification", target_key: "R3", previous: "Budget ₹50,000", previous_evidence: [], instruction: "Budget 60,000 kar do", normalized: "Change", confidence: "clear", ambiguities: [], values: [], topics: [], ...over });
const start = (...changes) => addMessage(createWorkspace(response), "m", "rules", changes);
const approve = (ws, i, options = {}) => decide(ws, ws.proposals[i].id, "approved", options);
const title = (ws, key) => ws.requirements.find((r) => r.key === key).title;
const generated = (key) => ({
  criteria: [{ id: `AC-${key}-1`, requirement_key: key, text: "c", measurable: true, origin: "suggested", evidence: [] }],
  tests: [{ id: `TC-${key}-1`, requirement_key: key, criterion_id: `AC-${key}-1`, type: "positive", scenario: `${key} works`, preconditions: [], steps: [], expected: "e", origin: "suggested", evidence: [] }], gaps: [],
});

describe("approving safely", () => {
  it("does not let a second pending value silently replace an approved one", () => {
    let ws = start(change(), change({ instruction: "Budget 70,000 kar do" }));
    expect(approve(ws, 0)).toBe(ws); // both are undecided and disagree
    ws = approve(ws, 0, { wording: "Budget ₹60,000", warningsAccepted: true });
    expect(title(ws, "R3")).toBe("Budget ₹60,000");
    expect(approvalWarnings(ws, ws.proposals[1])[0].text).toContain("has changed since");
    expect(approve(ws, 1, { wording: "Budget ₹70,000" })).toBe(ws);
    expect(title(approve(ws, 1, { wording: "Budget ₹70,000", warningsAccepted: true }), "R3")).toBe("Budget ₹70,000");
  });

  it("never brings back a removed requirement through an old proposal", () => {
    let ws = start(change({ type: "removal", target_key: "R2", instruction: "no payment" }), change({ target_key: "R2", instruction: "payment by UPI" }));
    ws = approve(ws, 0, { warningsAccepted: true });
    expect(approve(ws, 1, { warningsAccepted: true })).toBe(ws);
    expect(approvalWarnings(ws, ws.proposals[1])[0].blocks).toBe(true);
  });

  it("asks before a contradiction replaces the record, and refuses to add the same item twice", () => {
    const clash = start(change({ type: "contradiction" }));
    expect(approve(clash, 0)).toBe(clash);
    const twin = start(change({ type: "addition", target_key: null, instruction: "Login" }));
    expect(approve(twin, 0, { warningsAccepted: true })).toBe(twin);
  });

  it("is not stale once a change has been undone", () => {
    let ws = start(change());
    ws = undoDecision(approve(ws, 0, { wording: "Budget ₹60,000" }), ws.proposals[0].id);
    expect(title(ws, "R3")).toBe("Budget ₹50,000");
    expect(approvalWarnings(ws, ws.proposals[0])).toEqual([]);
    expect(title(approve(ws, 0, { wording: "Budget ₹60,000" }), "R3")).toBe("Budget ₹60,000");
  });

  it("splits one instruction about several requirements into separate decisions", () => {
    let ws = start(change({ type: "removal", target_key: "R1", instruction: "remove payment and login", candidates: ["R1", "R2"], confidence: "uncertain", ambiguities: ["Could refer to more than one requirement: x"] }));
    ws = splitProposal(ws, ws.proposals[0].id);
    expect(ws.proposals.map((p) => [p.target_key, p.decision])).toEqual([["R1", "pending"], ["R2", "pending"]]);
    ws = approve(ws, 1, { meaningConfirmed: true });
    expect(ws.requirements.filter((r) => r.removed).map((r) => r.key)).toEqual(["R2"]);
  });

  it("keeps stated and inferred impact apart", () => {
    const impact = impactOf(createWorkspace(response), response, change({ type: "removal", target_key: "R1" }));
    expect([impact.direct.map((d) => d.key), impact.inferred.map((d) => d.key)]).toEqual([["R2"], ["R3"]]);
  });
});

describe("removing and restoring payment", () => {
  it("keeps every view in step", () => {
    let ws = mergeGenerated(mergeGenerated(start(change({ type: "removal", target_key: "R2", instruction: "payment nahi chahiye" })), generated("R1"), ["R1"]), generated("R2"), ["R2"]);
    for (const key of ["R1", "R2"]) ws = updateItem(ws, "tests", `TC-${key}-1`, { review: "approved" });
    ws = updateItem(ws, "tests", "TC-R2-1", { run: "passed" });
    const before = currentScope(ws, response);

    ws = approve(ws, 0);
    const scope = currentScope(ws, response);
    expect(scope.rows.map((r) => r.key)).toEqual(["R1", "R3", "R4"]);
    expect(scopeCsv(scope)).not.toContain('"R2"');
    expect(testsCsv(ws)).not.toContain("TC-R2-1");
    expect(currentBrief(scope).split("## Removed")[0]).not.toContain("payment");
    expect(archivedTests(ws)).toMatchObject([{ id: "TC-R2-1", run: "passed" }]);
    expect(ws.tests.find((t) => t.id === "TC-R1-1")).toMatchObject({ review: "approved", stale: false });

    ws = undoDecision(ws, ws.proposals[0].id);
    const restored = currentScope(ws, response);
    expect(restored.rows.map(({ version, ...r }) => r)).toEqual(before.rows.map(({ version, ...r }) => r));
    expect(archivedTests(ws)).toEqual([]);
    expect(ws.tests.find((t) => t.id === "TC-R2-1")).toMatchObject({ review: "approved", stale: false, run: "passed" });
    expect(ws.requirements.find((r) => r.key === "R2").versions).toHaveLength(3); // history is never rewritten
  });

  it("records each manual result with the requirement version it was run against", () => {
    let ws = updateItem(mergeGenerated(start(change()), generated("R3"), ["R3"]), "tests", "TC-R3-1", { run: "passed" });
    ws = updateItem(approve(ws, 0), "tests", "TC-R3-1", { run: "failed" });
    expect(ws.tests[0].runs.map((r) => [r.run, r.version])).toEqual([["passed", 1], ["failed", 2]]);
  });
});

describe("exclusions", () => {
  it("are counted on their own, are not tested, and appear in the brief", () => {
    const scope = currentScope(createWorkspace(response), response);
    expect(scope.counts).toMatchObject({ confirmed: 3, unclear: 0, excluded: 1 });
    expect(testableRequirements(createWorkspace(response)).map((r) => r.key)).not.toContain("R4");
    expect(currentBrief(scope)).toContain("## Excluded by the client");
    expect(scopeCsv(scope)).toContain("EXCLUDED BY CLIENT");
  });
});

describe("imported projects", () => {
  const project = (edit) => { const p = JSON.parse(JSON.stringify(makeProject({ response: SAMPLE_RESPONSE, text: SAMPLE_TEXT, isSample: true }, createWorkspace(SAMPLE_RESPONSE), null, []))); edit(p); return p; };
  it("accepts an untouched export", () => expect(() => parseProject(project(() => {}))).not.toThrow());
  it.each([
    ["an invented quote", (p) => { p.workspace.requirements[0].quotes = ["the client never wrote this"]; }],
    ["evidence moved in the response", (p) => { p.result.response.requirements[0].evidence[0].backend.matched_text = "something else"; }],
    ["an unknown status", (p) => { p.workspace.requirements[0].status = "APPROVED"; }],
    ["an unknown decision", (p) => { p.workspace.proposals = [{ id: "c", instruction: "x", type: "removal", decision: "auto" }]; }],
    ["a change to an unknown requirement", (p) => { p.workspace.proposals = [{ id: "c", instruction: "x", type: "removal", decision: "pending", target_key: "R999" }]; }],
    ["an object where text belongs", (p) => { p.workspace.audit = [{ action: {}, at: "x" }]; }],
    ["a repeated id", (p) => { p.workspace.requirements.push(p.workspace.requirements[0]); }],
  ])("rejects %s", (_, edit) => expect(() => parseProject(project(edit))).toThrow(/damaged|unexpected format/));
});

describe("requests", () => {
  afterEach(() => vi.unstubAllGlobals());
  const reply = (body, status = 200) => ({ ok: status < 400, status, headers: new Headers({ "Retry-After": "7" }), json: async () => body });

  it("never repeats an AI request, which could be billed twice", async () => {
    const fetch = vi.fn().mockResolvedValue(reply({}, 503));
    vi.stubGlobal("fetch", fetch);
    await expect(generateTests([], "ai")).rejects.toThrow();
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("says how long to wait after a rate limit", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ error: { message: "Too many requests." } }, 429)));
    await expect(reconcileMessage("hello", [], "rules")).rejects.toThrow("7 seconds");
  });

  it.each([{ target_key: "R9" }, { type: "approve_all" }, { instruction: "not in the message" }])("rejects a reply with %o", async (wrong) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ proposals: [{ type: "removal", target_key: "R1", instruction: "hello", start: 0, end: 5, ambiguities: [], normalized: "n", ...wrong }] })));
    await expect(reconcileMessage("hello", [{ key: "R1", title: "a", status: "CONFIRMED", quotes: [] }], "rules")).rejects.toThrow("unexpected");
  });

  it("offers rule-based analysis only when it is passed in", () => {
    const onLocal = vi.fn();
    render(<ErrorBanner error={{ kind: "timeout", message: "Slow.", retryable: true }} onLocal={onLocal} />);
    fireEvent.click(screen.getByRole("button", { name: /rule-based/ }));
    expect(onLocal).toHaveBeenCalledOnce();
  });
});

it("suggests the next step from the state of the project", () => {
  expect(nextStep(createWorkspace(response)).tab).toBe("tests");
  expect(nextStep(start(change())).tab).toBe("changes");
  expect(nextStep(start(change()), false).tab).toBe("advanced");
});

describe("one current state in every view", () => {
  const change2 = (over) => ({ ...change(), previous: null, ...over });
  const pay = SAMPLE_RESPONSE.requirements.find((r) => r.title === "Payment integration").id;
  const login = SAMPLE_RESPONSE.requirements.find((r) => r.title === "Login functionality").id;
  const agree = (ws) => {
    const view = approvedView(draftFromResponse(SAMPLE_RESPONSE), ws).draft;
    const scope = currentScope(ws, SAMPLE_RESPONSE);
    expect(new Set(view.questions.map((q) => q.text))).toEqual(new Set(scope.questions));
    expect(new Set(view.deliverables.map((d) => d.text))).toEqual(new Set([...scope.rows.flatMap((r) => r.deliverables), ...scope.otherDeliverables]));
    expect(view.scope.length).toBe(scope.counts.confirmed);
    return view;
  };

  it("agrees after a removal, an addition, a modification and each undo", () => {
    let ws = addMessage(createWorkspace(SAMPLE_RESPONSE), "m", "rules", [
      change2({ type: "removal", target_key: pay, instruction: "no payment" }), change2({ type: "addition", target_key: null, instruction: "add chat" }), change2({ target_key: login, instruction: "login by phone" })]);
    agree(ws);
    ws = approve(ws, 0);
    const view = agree(ws);
    expect(JSON.stringify([view.questions, view.toBeConfirmed])).not.toMatch(/payment/i); // the gateway question went with it
    ws = approve(ws, 1, { wording: "Chat" });
    agree(ws);
    ws = approve(ws, 2, { wording: "Login by phone number" });
    agree(ws);
    for (const i of [0, 1, 2]) { ws = undoDecision(ws, ws.proposals[i].id); agree(ws); }
  });

  it("treats a proposal as stale when the requirement changed while the message was being compared", () => {
    const sent = createWorkspace(response);
    let ws = approve(addMessage(sent, "a", "rules", [change()]), 0, { wording: "Budget ₹60,000" });
    ws = addMessage(ws, "b", "rules", [change({ instruction: "Budget 70,000 kar do" })], sent.requirements);
    expect(approvalWarnings(ws, ws.proposals[1])[0].text).toContain("has changed since");
  });
});

it("names an addition in the client's own words", () => {
  expect(["Also add a photo gallery.", "Please include the FAQ page", "We need chat"].map(additionTitle)).toEqual(["Photo gallery", "FAQ page", "We need chat"]);
});
