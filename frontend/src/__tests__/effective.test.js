import { describe, expect, it } from "vitest";
import { addMessage, canUndo, createWorkspace, decide, mergeGenerated, undoDecision, updateItem } from "../lib/workspace.js";
import { approvedIntelligence, approvedView } from "../lib/effective.js";
import { languageWarnings, needsLanguageCheck } from "../lib/languageCheck.js";
import { draftFromResponse, toFormatDraft } from "../lib/draft.js";
import { formatBriefMarkdown, formatBriefText } from "../lib/format.js";
import { SAMPLE_RESPONSE as R } from "../data/sampleResponse.js";

const change = (ws, over, options) => {
  const next = addMessage(ws, over.instruction, "rules", [{ confidence: "clear", target_key: "R3", type: "removal", instruction: "drop it", ...over }]);
  return decide(next, next.proposals.at(-1).id, "approved", options);
};
const brief = (ws, format = formatBriefText) => format(toFormatDraft(approvedView(draftFromResponse(R), ws).draft), R.project_type);
const gone = "Admin dashboard";

describe("approved changes in the brief", () => {
  it("removes a removed requirement from scope, deliverables, questions and overview", () => {
    const ws = change(createWorkspace(R), {});
    for (const format of [formatBriefText, formatBriefMarkdown]) {
      const out = brief(ws, format);
      const [body] = out.split(/SOURCE EVIDENCE|## Source evidence/);
      expect(body).not.toContain(gone);
      expect(out).toContain("REMOVED BY APPROVED CHANGE");
    }
    const view = approvedView(draftFromResponse(R), ws);
    expect(view.draft.deliverables.some((d) => d.requirementId === "R3")).toBe(false);
    expect(view.draft.questions.some((q) => q.requirementIds.join() === "R3")).toBe(false);
  });

  it("shows new wording for a modification and lists an addition once", () => {
    let ws = change(createWorkspace(R), { type: "modification", instruction: "reports only" }, { wording: "Reports dashboard" });
    ws = change(ws, { type: "addition", target_key: null, instruction: "add chat" }, { wording: "Live chat" });
    const body = brief(ws).split("SOURCE EVIDENCE")[0];
    expect(body).toContain("Reports dashboard (approved change)");
    expect(body).toContain("Live chat (approved change)");
    expect(body).not.toContain("- Admin dashboard");
  });

  it("is untouched without approvals and after undo, and never edits the source draft", () => {
    const draft = draftFromResponse(R);
    const ws = createWorkspace(R);
    expect(approvedView(draft, ws).draft).toBe(draft);
    const copy = JSON.stringify(draft);
    const changed = change(ws, {});
    approvedView(draft, changed);
    expect(JSON.stringify(draft)).toBe(copy);
    expect(approvedView(draft, undoDecision(changed, changed.proposals[0].id)).applied).toBe(0);
  });

  it("drops analysis notes about affected requirements", () => {
    const info = { constraints: [{ requirement_id: "R3" }, { requirement_id: "R2" }], requirements: [], edges: [{ source: "R3", target: "R2" }] };
    expect(approvedIntelligence(info, new Set(["R3"]))).toMatchObject({ constraints: [{ requirement_id: "R2" }], edges: [] });
  });
});

describe("undo", () => {
  it("restores the requirement, tests and pending state, keeping history", () => {
    let ws = mergeGenerated(createWorkspace(R), { criteria: [], gaps: [], tests: [{ id: "T1", requirement_key: "R3", criterion_id: "C1", type: "positive", scenario: "s", preconditions: [], steps: [], expected: "e", origin: "stated", evidence: [] }] }, ["R3"]);
    ws = updateItem(ws, "tests", "T1", { review: "approved" });
    const done = change(ws, {});
    const back = undoDecision(done, done.proposals[0].id);
    const r3 = back.requirements.find((r) => r.key === "R3");
    expect(r3).toMatchObject({ removed: false, changed: false, title: gone });
    expect(r3.versions.at(-1).source).toBe("Approval undone");
    expect(back.tests[0]).toMatchObject({ review: "approved", stale: false });
    expect(back.proposals[0].decision).toBe("pending");
  });

  it("requires newest-first for the same requirement", () => {
    let ws = change(createWorkspace(R), { type: "modification", instruction: "a" }, { wording: "A" });
    ws = change(ws, { type: "modification", instruction: "b" }, { wording: "B" });
    expect(canUndo(ws, ws.proposals[0])).toBe(false);
    expect(undoDecision(ws, ws.proposals[0].id)).toBe(ws);
    ws = undoDecision(ws, ws.proposals[1].id);
    expect(ws.requirements.find((r) => r.key === "R3").title).toBe("A");
    expect(canUndo(ws, ws.proposals[0])).toBe(true);
  });

  it("withdraws an added requirement and reopens rejected ones", () => {
    const ws = change(createWorkspace(R), { type: "addition", target_key: null, instruction: "add chat" });
    const back = undoDecision(ws, ws.proposals[0].id);
    expect(back.requirements.at(-1).removed).toBe(true);
    const rejected = decide(back, back.proposals[0].id, "rejected");
    expect(undoDecision(rejected, rejected.proposals[0].id).proposals[0].decision).toBe("pending");
  });
});

describe("language check", () => {
  it("runs only for non-English text and flags only tentative confirmed evidence", () => {
    expect(needsLanguageCheck("Build a shop with login. Make it hai-end.")).toBe(true);
    expect(needsLanguageCheck("Build a shop with login.")).toBe(false);
    const reqs = [{ id: "R1", status: "CONFIRMED", evidence: [{ quote: "login venum", backend: { verified: true } }] }];
    const statement = { original: "maybe login venum", language: "tanglish", needs_clarification: true };
    expect(Object.keys(languageWarnings(reqs, [statement]))).toEqual(["R1"]);
    expect(languageWarnings(reqs, [{ ...statement, needs_clarification: false }])).toEqual({});
  });
});
