import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "../App.jsx";
import { AnalysisSummary } from "../components/AnalysisSummary.jsx";
import { MessageGenerator } from "../components/MessageGenerator.jsx";
import { SAMPLE_RESPONSE, SAMPLE_TEXT } from "../data/sampleResponse.js";
import { draftFromResponse, isDirty } from "../lib/draft.js";
import { formatBriefText, formatClientMessage } from "../lib/format.js";
import { buildSegments, evidenceSpans } from "../lib/highlight.js";
import { clone, jsonResponse, req } from "./fixtures.js";

const Q = [
  { text: "How many pages are needed?", topic: "the expected number of pages", priority: "HIGH" },
  { text: "What is the delivery date?", topic: "the preferred delivery date", priority: "HIGH" },
  { text: "Who will handle hosting?", topic: "whether hosting setup is included in our responsibilities", priority: "MEDIUM" },
];

describe("formatClientMessage", () => {
  it("builds the short professional message from question topics only", () => {
    expect(formatClientMessage(Q, "short")).toBe(
      "Hi, thanks for sharing the project requirements. Before starting development, could you please confirm the expected number of pages, the preferred delivery date and whether hosting setup is included in our responsibilities?\n\nThanks!",
    );
  });
  it("detailed style numbers the question texts in priority order", () => {
    const out = formatClientMessage(Q, "detailed");
    expect(out).toMatch(/1\. How many pages are needed\?\n2\. What is the delivery date\?\n3\. Who will handle hosting\?/);
  });
  it("invents nothing: no questions means no message, and untopiced questions are quoted as asked", () => {
    expect(formatClientMessage([], "short")).toBe("");
    const out = formatClientMessage([{ text: "Which CRM?", priority: "LOW" }], "short");
    expect(out).toContain("1. Which CRM?");
    expect(out).not.toMatch(/please confirm/);
  });
});

describe("MessageGenerator", () => {
  beforeEach(() => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(), readText: vi.fn() } });
  });
  it("is editable, copyable, and can be regenerated; it never calls the network", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const onToast = vi.fn();
    const user = userEvent.setup();
    render(<MessageGenerator questions={Q} onToast={onToast} />);
    const box = screen.getByRole("textbox", { name: "Message to the client" });
    expect(box.value).toContain("the expected number of pages");
    fireEvent.change(box, { target: { value: "My own words" } });
    expect(box).toHaveValue("My own words");
    await user.click(screen.getByRole("button", { name: "Regenerate from questions" }));
    expect(box.value).toContain("Before starting development");
    await user.click(screen.getByRole("button", { name: "Copy message" }));
    await waitFor(() => expect(onToast).toHaveBeenCalledWith("Message copied!", true));
    await user.click(screen.getByRole("button", { name: "Detailed" }));
    expect(box.value).toMatch(/1\. /);
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

describe("AnalysisSummary", () => {
  it("counts come from the response and a conflict is surfaced", () => {
    const r = clone(SAMPLE_RESPONSE);
    r.requirements[4].is_contradiction = true;
    r.prompt_injection_detected = true;
    render(<AnalysisSummary response={r} isSample={false} />);
    const stats = screen.getByTestId("summary-stats");
    expect(within(stats).getByText("Confirmed").nextSibling).toHaveTextContent("4");
    expect(within(stats).getByText("Conflicts").nextSibling).toHaveTextContent("1");
    expect(screen.getByRole("note")).toHaveTextContent(/cannot remove it/);
  });
});

describe("evidence spans and Unicode", () => {
  it("returns every repeated occurrence, ignoring any that fail the self-check", () => {
    const text = "login here, and login there";
    const backend = {
      verified: true, start: 0, end: 5, matched_text: "login",
      occurrences: [
        { start: 0, end: 5, matched_text: "login" },
        { start: 16, end: 21, matched_text: "login" },
        { start: 3, end: 8, matched_text: "login" }, // wrong: must be rejected
      ],
    };
    expect(evidenceSpans(text, backend)).toEqual([{ start: 0, end: 5 }, { start: 16, end: 21 }]);
  });
  it("active span survives emoji and Tamil before the quote", () => {
    const text = "\u{1F600} \u0BB5\u0BA3\u0B95\u0BCD\u0B95\u0BAE\u0BCD login needed";
    const start = text.indexOf("login");
    const segs = buildSegments(text, [], { start, end: start + 5 });
    expect(segs.find((s) => s.active).text).toBe("login");
    expect(segs.map((s) => s.text).join("")).toBe(text);
  });
  it("an out-of-range active span is ignored instead of crashing", () => {
    const segs = buildSegments("abc", [], { start: 2, end: 99 });
    expect(segs.some((s) => s.active)).toBe(false);
  });
  it("unverified evidence yields no spans (graceful fallback)", () => {
    expect(evidenceSpans("abc", { verified: false })).toEqual([]);
  });
});

describe("App: evidence, drafts and duplicate submissions", () => {
  let fetchMock;
  beforeEach(() => {
    window.location.hash = "#analyse";
    window.scrollTo = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
    fetchMock = vi.fn();
    globalThis.fetch = fetchMock;
  });

  async function loadSample(user) {
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
  }

  it("clicking an evidence quote highlights and scrolls to it in the original request", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    const card = document.querySelector('[data-requirement-id="R2"]');
    await user.click(within(card).getByRole("button", { name: /Show in request: login functionality/ }));
    const active = document.querySelector("[data-active='true']");
    expect(active.textContent).toBe("login functionality");
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
  });

  it("shows the reason and a verification badge next to each requirement", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    const card = document.querySelector('[data-requirement-id="R5"]');
    expect(within(card).getByTestId("requirement-reason")).toBeInTheDocument();
    expect(within(card).getAllByText("Verified").length).toBeGreaterThan(0);
    expect(within(card).getByText("Visual design", { selector: "span" })).toBeInTheDocument(); // category chip
  });

  it("editing the brief never changes requirement statuses, evidence or the summary counts", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    const before = screen.getByTestId("summary-stats").textContent;
    const quotesBefore = [...document.querySelectorAll("figure blockquote, figure button")].map((n) => n.textContent);
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    fireEvent.change(screen.getByLabelText("Confirmed scope item 1"), { target: { value: "Something else entirely" } });
    expect(screen.getByTestId("summary-stats").textContent).toBe(before);
    expect([...document.querySelectorAll("figure blockquote, figure button")].map((n) => n.textContent)).toEqual(quotesBefore);
    expect(screen.getByRole("heading", { name: /Confirmed \(4\)/ })).toBeInTheDocument();
    expect(isDirty(draftFromResponse(SAMPLE_RESPONSE), SAMPLE_RESPONSE)).toBe(false);
  });

  it("ignores a second submission while the first is still running", async () => {
    let release;
    fetchMock.mockReturnValue(new Promise((res) => { release = res; }));
    const user = userEvent.setup();
    render(<App />);
    fireEvent.change(screen.getByRole("textbox", { name: /paste the client/i }), { target: { value: SAMPLE_TEXT } });
    const btn = screen.getByRole("button", { name: /analyse request/i });
    await user.click(btn);
    fireEvent.click(btn);
    fireEvent.click(btn);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    release(jsonResponse(clone(SAMPLE_RESPONSE)));
  });

  it("the message generator is shown after the questions and the brief shows conflicts when present", async () => {
    const r = clone(SAMPLE_RESPONSE);
    r.brief.conflicts = ['Number of pages: "one-page" vs "five separate pages" \u2014 which?'];
    fetchMock.mockResolvedValue(jsonResponse(r));
    const user = userEvent.setup();
    render(<App />);
    fireEvent.change(screen.getByRole("textbox", { name: /paste the client/i }), { target: { value: SAMPLE_TEXT } });
    await user.click(screen.getByRole("button", { name: /analyse request/i }));
    expect(await screen.findByRole("heading", { name: /Conflicts in the request/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Message to the client" })).toBeInTheDocument();
    expect(formatBriefText({ ...{ overview: "", scope: [], toBeConfirmed: [], deliverables: [], conflicts: r.brief.conflicts } }, "website")).toContain("CONFLICTS IN THE REQUEST");
  });
});
