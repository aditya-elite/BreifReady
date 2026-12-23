import { describe, expect, it } from "vitest";
import { buildSegments, collectSpans, isHighlightable } from "../lib/highlight.js";
import { backendFor, req } from "./fixtures.js";

const GRIN = "\u{1F600}";
const FAMILY = "\u{1F468}\u200D\u{1F469}\u200D\u{1F467}";

describe("isHighlightable (mandatory self-check)", () => {
  const text = "Build a modern website";

  it("accepts a verified span whose slice equals matched_text", () => {
    expect(isHighlightable(text, backendFor(text, "modern"))).toBe(true);
  });

  it.each([
    ["unverified", { verified: false }],
    ["null start", { start: null }],
    ["null end", { end: null }],
    ["mismatching matched_text", { matched_text: "Modern" }],
    ["shifted offsets", { start: 7, end: 13 }],
    ["end beyond text", { end: 999 }],
    ["empty span", { start: 8, end: 8 }],
    ["negative start", { start: -1 }],
    ["fractional offset", { start: 8.5 }],
    ["missing matched_text", { matched_text: null }],
  ])("rejects %s", (_, patch) => {
    expect(isHighlightable(text, { ...backendFor(text, "modern"), ...patch })).toBe(false);
  });

  it("rejects missing backend objects", () => {
    expect(isHighlightable(text, undefined)).toBe(false);
    expect(isHighlightable(text, null)).toBe(false);
  });

  it("uses UTF-16 offsets: correct with emoji before the quote", () => {
    const t = `${GRIN} Build a modern site`;
    const b = { verified: true, start: 11, end: 17, matched_text: "modern" }; // what the backend sends
    expect(t.slice(11, 17)).toBe("modern");
    expect(isHighlightable(t, b)).toBe(true);
    // the same offsets counted in code points (the classic bug) would be off by one
    expect(isHighlightable(t, { ...b, start: 10, end: 16 })).toBe(false);
  });

  it("works with a ZWJ emoji sequence inside the quote and with CRLF", () => {
    const t = `we love ${FAMILY} and\r\nmodern`;
    expect(isHighlightable(t, backendFor(t, FAMILY))).toBe(true);
    expect(isHighlightable(t, backendFor(t, "and\r\nmodern"))).toBe(true);
  });
});

describe("buildSegments", () => {
  const text = "Build a modern website with login. Complete it ASAP.";

  it("always reproduces the original text exactly", () => {
    const reqs = [
      req("R1", "Site", "CONFIRMED", text, ["Build a modern website"]),
      req("R2", "Design", "UNCLEAR", text, ["modern"]),
      req("R3", "Login", "CONFIRMED", text, ["login"]),
      req("R4", "Deadline", "UNCLEAR", text, ["ASAP"]),
    ];
    const segs = buildSegments(text, reqs);
    expect(segs.map((s) => s.text).join("")).toBe(text);
  });

  it("handles overlapping spans: innermost span wins, outer pieces keep their own", () => {
    const reqs = [
      req("R1", "Site", "CONFIRMED", text, ["Build a modern website"]),
      req("R2", "Design", "UNCLEAR", text, ["modern"]),
    ];
    const marked = buildSegments(text, reqs).filter((s) => s.top);
    expect(marked.map((s) => [s.text, s.top.reqId, s.top.status])).toEqual([
      ["Build a ", "R1", "CONFIRMED"],
      ["modern", "R2", "UNCLEAR"],
      [" website", "R1", "CONFIRMED"],
    ]);
    expect(marked[1].covering.map((s) => s.reqId).sort()).toEqual(["R1", "R2"]);
  });

  it("handles partially overlapping and identical spans", () => {
    const reqs = [
      req("R1", "A", "CONFIRMED", text, ["Build a modern"]),
      req("R2", "B", "CONFIRMED", text, ["modern website"]),
      req("R3", "C", "UNCLEAR", text, ["modern website"]),
    ];
    const segs = buildSegments(text, reqs);
    expect(segs.map((s) => s.text).join("")).toBe(text);
    expect(segs.find((s) => s.text === "modern").covering).toHaveLength(2 + 1);
  });

  it("ignores MISSING items and spans that fail the self-check", () => {
    const bad = req("R1", "Bad", "CONFIRMED", text, ["modern"]);
    bad.evidence[0].backend.matched_text = "MODERN";
    const reqs = [bad, req("R2", "Missing", "MISSING", text, [])];
    expect(collectSpans(text, reqs)).toEqual([]);
    const segs = buildSegments(text, reqs);
    expect(segs).toHaveLength(1);
    expect(segs[0].top).toBeNull();
    expect(segs[0].text).toBe(text);
  });

  it("slices by UTF-16 units so emoji before a quote do not shift highlights", () => {
    const t = `${GRIN}${GRIN} Build a modern site`;
    const segs = buildSegments(t, [req("R1", "Design", "UNCLEAR", t, ["modern"])]);
    expect(segs.find((s) => s.top).text).toBe("modern");
    expect(segs.map((s) => s.text).join("")).toBe(t);
  });
});
