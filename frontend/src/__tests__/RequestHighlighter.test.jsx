import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RequestHighlighter } from "../components/RequestHighlighter.jsx";
import { RequirementGroups } from "../components/RequirementGroups.jsx";
import { liveResponse, req } from "./fixtures.js";

const GRIN = "\u{1F600}";

function setup(text, requirements, props = {}) {
  const onSelect = vi.fn();
  const onHover = vi.fn();
  const utils = render(
    <RequestHighlighter text={text} requirements={requirements} focusedId={null} pinnedId={null} onSelect={onSelect} onHover={onHover} {...props} />,
  );
  const container = screen.getByTestId("request-text");
  return { ...utils, container, onSelect, onHover, marks: () => [...container.querySelectorAll("mark")] };
}

describe("RequestHighlighter", () => {
  it("highlights the exact quote when emoji precede it (UTF-16 slicing)", () => {
    const text = `${GRIN}${GRIN} Build a modern site`;
    const { marks, container } = setup(text, [req("R1", "Design", "UNCLEAR", text, ["modern"])]);
    expect(marks().map((m) => m.textContent)).toEqual(["modern"]);
    expect(container.textContent).toBe(text);
  });

  it("highlights across a CRLF and renders the text unmodified", () => {
    const text = "Build a site\r\nwith login functionality please";
    const { marks, container } = setup(text, [req("R1", "Login", "CONFIRMED", text, ["site\r\nwith login"])]);
    expect(marks().map((m) => m.textContent)).toEqual(["site\r\nwith login"]);
    expect(container.textContent).toBe(text);
    expect(container.className).toContain("whitespace-pre-wrap");
  });

  it("skips a highlight whose matched_text does not equal the slice, without crashing", () => {
    const text = "Build a modern website";
    const r = req("R1", "Design", "UNCLEAR", text, ["modern"]);
    r.evidence[0].backend.matched_text = "mod3rn";
    const { marks, container } = setup(text, [r]);
    expect(marks()).toHaveLength(0);
    expect(container.textContent).toBe(text);
  });

  it.each([
    ["verified is false", { verified: false, start: null, end: null, matched_text: null }],
    ["verified but offsets omitted by the backend", { start: null, end: null, matched_text: null }],
    ["offsets out of range", { start: 500, end: 510 }],
  ])("shows no highlight when %s", (_, patch) => {
    const text = "Build a modern website";
    const r = req("R1", "Design", "UNCLEAR", text, ["modern"]);
    Object.assign(r.evidence[0].backend, patch);
    const { marks, container } = setup(text, [r]);
    expect(marks()).toHaveLength(0);
    expect(container.textContent).toBe(text);
    expect(screen.getByText(/can.t be highlighted precisely/)).toBeInTheDocument();
  });

  it("handles overlapping spans and selects the right requirement on click", async () => {
    const user = userEvent.setup();
    const text = "Build a modern website today";
    const reqs = [
      req("R1", "Website development", "CONFIRMED", text, ["Build a modern website"]),
      req("R2", "Visual design", "UNCLEAR", text, ["modern"]),
    ];
    const { marks, container, onSelect } = setup(text, reqs);
    expect(marks().map((m) => [m.textContent, m.dataset.status])).toEqual([
      ["Build a ", "CONFIRMED"],
      ["modern", "UNCLEAR"],
      [" website", "CONFIRMED"],
    ]);
    expect(container.textContent).toBe(text);
    await user.click(marks()[1]);
    expect(onSelect).toHaveBeenLastCalledWith("R2");
    await user.click(marks()[0]);
    expect(onSelect).toHaveBeenLastCalledWith("R1");
  });

  it("is keyboard operable and exposes a non-colour status label", async () => {
    const user = userEvent.setup();
    const text = "Complete it ASAP";
    const { marks, onSelect } = setup(text, [req("R1", "Delivery deadline", "UNCLEAR", text, ["ASAP"])]);
    const mark = marks()[0];
    expect(mark).toHaveAttribute("aria-label", "Unclear: Delivery deadline");
    mark.focus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith("R1");
  });

  it("emphasises the focused requirement's highlight", () => {
    const text = "Build a modern website";
    const reqs = [req("R1", "Site", "CONFIRMED", text, ["Build a modern website"])];
    const { marks, rerender, onSelect, onHover } = setup(text, reqs);
    expect(marks()[0].dataset.focused).toBeUndefined();
    rerender(<RequestHighlighter text={text} requirements={reqs} focusedId="R1" pinnedId="R1" onSelect={onSelect} onHover={onHover} />);
    expect(marks()[0].dataset.focused).toBe("true");
  });

  it("renders model- and client-supplied markup as inert text (no HTML injection)", () => {
    const text = 'Need <img src=x onerror="window.__xss=1"> and <script>alert(1)</script> site';
    const r = req("R1", "<b>Bold title</b>", "CONFIRMED", text, ["<img src=x onerror=\"window.__xss=1\">"]);
    const { container } = setup(text, [r]);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toBe(text);
    expect(window.__xss).toBeUndefined();
  });

  it("shows the legend including Missing: nothing to highlight", () => {
    setup("Build a site", []);
    const legend = screen.getByRole("list", { name: /highlight legend/i });
    expect(within(legend).getByText(/Confirmed/)).toBeInTheDocument();
    expect(within(legend).getByText(/Unclear/)).toBeInTheDocument();
    expect(within(legend).getByText(/Missing.*nothing to highlight/)).toBeInTheDocument();
  });
});

describe("RequirementGroups", () => {
  const baseProps = { focusedId: null, pinnedId: null, onHover: vi.fn(), onPin: vi.fn(), onProjectTypeChange: vi.fn(), canReanalyse: true, busy: false };

  it("groups with counts and shows pills, badges, warnings and 'Not stated in request'", () => {
    const text = "Fast fast site. Fast checkout.";
    const response = liveResponse();
    response.requirements = [
      req("R1", "Checkout", "CONFIRMED", text, ["checkout"]),
      req("R2", "Speed", "UNCLEAR", text, ["Fast"], { vague_term: "Fast", clarification_needed: "Target load time?" }),
      req("R3", "Hosting", "MISSING", text, [], { source: "model_suggested" }),
      req("R4", "Pages", "MISSING", text, [], { source: "checklist" }),
      req("R5", "Payments", "UNCLEAR", text, ["gateway"], { demoted: true, verification_warning: "Unverified quote \u2014 demoted from Confirmed for human review" }),
    ];
    response.requirements[1].evidence[0].backend.multiple_matches = true;
    response.requirements[4].evidence[0].backend = { verified: false, unit: "utf16", start: null, end: null, matched_text: null, multiple_matches: false };

    render(<RequirementGroups {...baseProps} response={response} text={text} />);
    expect(screen.getByRole("heading", { name: /Confirmed \(1\)/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Unclear \(2\)/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Missing \(2\)/ })).toBeInTheDocument();
    expect(screen.getByText("Multiple matches")).toBeInTheDocument();
    expect(screen.getAllByText("Verification warning").length).toBeGreaterThan(0);
    expect(screen.getByText(/Unverified quote .* demoted from Confirmed/)).toBeInTheDocument();
    expect(screen.getAllByText("Not stated in request")).toHaveLength(2);
    expect(screen.getByText("Checklist")).toBeInTheDocument();
    expect(screen.getByText("Model-suggested")).toBeInTheDocument();
    expect(screen.getByText(/Vague term:/)).toBeInTheDocument();
    expect(screen.getByText("Target load time?")).toBeInTheDocument();
    expect(screen.queryByText(/%/)).toBeNull(); // never shows accuracy or confidence percentages
  });

  it("project type dropdown reports the new type and is disabled for sample data", async () => {
    const user = userEvent.setup();
    const onProjectTypeChange = vi.fn();
    const response = liveResponse();
    const { rerender } = render(
      <RequirementGroups {...baseProps} onProjectTypeChange={onProjectTypeChange} response={response} text="x" />,
    );
    const select = screen.getByLabelText("Detected project type");
    expect(select).toHaveValue("ecommerce");
    await user.selectOptions(select, "ecommerce");
    expect(onProjectTypeChange).toHaveBeenCalledWith("ecommerce");
    rerender(<RequirementGroups {...baseProps} canReanalyse={false} response={response} text="x" />);
    expect(screen.getByLabelText("Detected project type")).toBeDisabled();
    expect(screen.getByText(/isn.t available for sample data/)).toBeInTheDocument();
  });

  it("renders titles and quotes as inert text", () => {
    const text = "Need a site";
    const response = liveResponse();
    response.requirements = [req("R1", "<img src=x onerror=1>", "CONFIRMED", text, ["Need a site"])];
    const { container } = render(<RequirementGroups {...baseProps} response={response} text={text} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("<img src=x onerror=1>")).toBeInTheDocument();
  });
});
