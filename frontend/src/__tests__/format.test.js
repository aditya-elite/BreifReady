import { describe, expect, it } from "vitest";
import { draftFromResponse, isDirty, toFormatDraft } from "../lib/draft.js";
import { formatBriefMarkdown, formatBriefText, formatQuestions, sortQuestions } from "../lib/format.js";
import { liveResponse } from "./fixtures.js";

describe("formatQuestions", () => {
  it("is clean, numbered, priority-sorted and free of ids or jargon", () => {
    const out = formatQuestions([
      { text: "Low one?", priority: "LOW" },
      { text: "High one?", priority: "HIGH" },
      { text: "Medium one?", priority: "MEDIUM" },
      { text: "Second high?", priority: "HIGH" },
      { text: "   ", priority: "HIGH" },
    ]);
    expect(out).toBe("1. High one?\n2. Second high?\n3. Medium one?\n4. Low one?");
    expect(out).not.toMatch(/HIGH|R\d|Q\d/);
  });

  it("sortQuestions is stable", () => {
    const qs = [{ text: "a", priority: "HIGH" }, { text: "b", priority: "HIGH" }];
    expect(sortQuestions(qs).map((q) => q.text)).toEqual(["a", "b"]);
  });
});

describe("brief formatting", () => {
  const draft = toFormatDraft(draftFromResponse(liveResponse()));

  it("plain text has every section, the suggested label and the disclaimer", () => {
    const out = formatBriefText(draft, "ecommerce");
    expect(out).toContain("Project type: E-commerce");
    expect(out).toMatch(/CONFIRMED SCOPE\n- E-commerce website/);
    expect(out).toMatch(/TO BE CONFIRMED\n- Visual design: "modern"/);
    expect(out).toContain("Suggested - requires client approval:");
    expect(out.trimEnd().endsWith("Draft for human review. Not a contract or a client-approved agreement.")).toBe(true);
  });

  it("markdown uses headings and a blockquote disclaimer", () => {
    const out = formatBriefMarkdown(draft, "ecommerce");
    expect(out).toMatch(/^# Project brief/);
    expect(out).toContain("## Confirmed scope");
    expect(out).toContain("## To be confirmed");
    expect(out).toContain("> Draft for human review.");
  });

  it("never lists To-be-confirmed items under confirmed scope", () => {
    const out = formatBriefText(draft, "website");
    const scope = out.split("CONFIRMED SCOPE\n")[1].split("\n\nTO BE CONFIRMED")[0];
    expect(scope).not.toMatch(/Visual design|Delivery deadline|not stated/);
  });

  it("reflects user edits and drops blank items", () => {
    const d = { ...draft, overview: "  Edited overview ", scope: ["Only this", "  "], toBeConfirmed: [] };
    const out = formatBriefText(d, "website");
    expect(out).toContain("Edited overview");
    expect(out).toMatch(/CONFIRMED SCOPE\n- Only this\n\nTO BE CONFIRMED\n\(nothing outstanding\)/);
  });
});

describe("draft", () => {
  it("isDirty detects edits and ignores no-ops", () => {
    const response = liveResponse();
    const draft = draftFromResponse(response);
    expect(isDirty(draft, response)).toBe(false);
    expect(isDirty({ ...draft, overview: draft.overview + "!" }, response)).toBe(true);
    const toggled = { ...draft, deliverables: draft.deliverables.map((d, i) => (i === 0 ? { ...d, checked: true } : d)) };
    expect(isDirty(toggled, response)).toBe(true);
  });

  it("does not mutate the response", () => {
    const response = liveResponse();
    const snapshot = JSON.stringify(response);
    draftFromResponse(response);
    expect(JSON.stringify(response)).toBe(snapshot);
  });
});
