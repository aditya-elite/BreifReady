import { describe, expect, it } from "vitest";
import { addMessage, createWorkspace, decide, undoDecision } from "../lib/workspace.js";
import { impactReport } from "../lib/impactReport.js";

const ev = (q) => [{ quote: q, backend: { verified: true, matched_text: q } }];
const response = {
  requirements: [
    { id: "R1", title: "Online payment", status: "CONFIRMED", evidence: ev("add online payment") },
    { id: "R2", title: "Budget", status: "CONFIRMED", evidence: ev("budget is 50,000") },
  ],
  deliverables: [{ item: "Payment page", requirement_id: "R1" }],
  intelligence: { edges: [] },
};
const proposal = (extra) => ({ type: "removal", target_key: "R1", previous: "Online payment", previous_evidence: ["add online payment"], instruction: "payment venam", normalized: "payment not wanted", language: "tanglish", confidence: "clear", ambiguities: [], reason: "Removal wording.", values: [], topics: [], source: "rules", ...extra });
const start = (extra) => addMessage(createWorkspace(response), "m", "rules", [proposal(extra)]);

describe("change-impact report", () => {
  it("shows original and new evidence, decision and impact", () => {
    let ws = start();
    ws = decide(ws, ws.proposals[0].id, "approved", { targetKey: "R1" });
    const html = impactReport(ws, response);
    for (const text of ["add online payment", "payment venam", "Approved", "Payment page", "Requirement removed from scope", "1 approved, 0 rejected"]) expect(html).toContain(text);
  });

  it("uses the requirement the reviewer picked, not the detected one", () => {
    let ws = start({ type: "modification" });
    ws = decide(ws, ws.proposals[0].id, "approved", { targetKey: "R2", wording: "Budget 60,000" });
    const section = impactReport(ws, response).split("<section>")[1].split("</section>")[0];
    expect(section).toContain("R2 Budget");
    expect(section).toContain("budget is 50,000");
    expect(section).not.toContain("add online payment");
    expect(section).toContain("R2 Budget 60,000");
  });

  it("does not present an undecided or undone change as applied", () => {
    let ws = start();
    ws = decide(ws, ws.proposals[0].id, "approved", { targetKey: "R1" });
    ws = undoDecision(ws, ws.proposals[0].id);
    const html = impactReport(ws, response);
    expect(html).toContain("No change made to the requirements.");
    expect(html).toContain("0 approved, 0 rejected, 0 waiting for client, 1 not decided");
  });

  it("escapes client text", () => {
    const html = impactReport(start({ instruction: "<img src=x onerror=alert(1)>" }), response);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img");
  });
});
