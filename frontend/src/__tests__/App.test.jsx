import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.jsx";
import { SAMPLE_TEXT } from "../data/sampleResponse.js";
import { apiError, clone, jsonResponse, liveResponse } from "./fixtures.js";

const fetchMock = vi.fn();

beforeEach(() => {
  window.location.hash = "#analyse";
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const textbox = () => screen.getByRole("textbox", { name: /paste the client/i });
const submitBtn = () => screen.getByRole("button", { name: /analyse request/i });

async function liveAnalyse(user, text = SAMPLE_TEXT) {
  fetchMock.mockResolvedValueOnce(jsonResponse(liveResponse()));
  fireEvent.change(textbox(), { target: { value: text } });
  await user.click(submitBtn());
  await screen.findByRole("heading", { name: /Confirmed \(4\)/ });
}

describe("input view", () => {
  it("shows the privacy notice, a live character count and the two buttons", async () => {
    render(<App />);
    expect(screen.getByText("Do not paste passwords, API keys, or confidential client personal data.")).toBeInTheDocument();
    expect(screen.getByText(/^0 \/ 8,000 characters/)).toBeInTheDocument();
    fireEvent.change(textbox(), { target: { value: "Hello \u{1F600}" } });
    expect(screen.getByText(/^7 \/ 8,000 characters/)).toBeInTheDocument(); // code points, like the backend
    expect(screen.getByRole("button", { name: "Load Sample Request" })).toBeEnabled();
  });

  it("disables submit when empty/whitespace or over the limit", () => {
    render(<App />);
    expect(submitBtn()).toBeDisabled();
    fireEvent.change(textbox(), { target: { value: "   \n " } });
    expect(submitBtn()).toBeDisabled();
    fireEvent.change(textbox(), { target: { value: "x".repeat(8001) } });
    expect(submitBtn()).toBeDisabled();
    expect(screen.getByText(/1 too many/)).toBeInTheDocument();
    fireEvent.change(textbox(), { target: { value: "Build a website" } });
    expect(submitBtn()).toBeEnabled();
  });

  it("shows a spinner and disables the button while loading, and allows cancelling", async () => {
    const user = userEvent.setup();
    fetchMock.mockImplementation((_, { signal }) => new Promise((_res, rej) => signal.addEventListener("abort", () => rej(new DOMException("x", "AbortError")))));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website" } });
    await user.click(submitBtn());
    const busy = await screen.findByRole("button", { name: /analysing/i });
    expect(busy).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent(/verifying every quote/i);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(submitBtn()).toBeEnabled());
    expect(screen.queryByRole("alert")).toBeNull(); // a cancel is not an error
  });
});

describe("sample mode", () => {
  it("loads the cached sample with a persistent banner and never calls the backend", async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(screen.queryByTestId("sample-banner")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    const banner = await screen.findByTestId("sample-banner");
    expect(banner).toHaveTextContent("Sample / demo data \u2014 not live AI analysis");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByTestId("request-text").textContent).toBe(SAMPLE_TEXT);
    expect(screen.getByRole("heading", { name: /Confirmed \(4\)/ })).toBeInTheDocument();
    // banner stays while interacting
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    expect(screen.getByTestId("sample-banner")).toBeInTheDocument();
  });

  it("highlights the sample exactly", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    const marks = [...(await screen.findByTestId("request-text")).querySelectorAll("mark")].map((m) => m.textContent);
    expect(marks).toEqual(["Build a ", "modern", " e-commerce website", "login functionality", "admin dashboard", "payment integration", "Complete it ASAP"]);
  });

  it("disables project-type override for sample data", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    expect(await screen.findByLabelText("Detected project type")).toBeDisabled();
  });

  it("the banner disappears after a live analysis and after reset", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    await user.click(await screen.findByRole("button", { name: "Analyse another request" }));
    expect(screen.queryByTestId("sample-banner")).toBeNull();
    expect(textbox()).toHaveValue("");
    await liveAnalyse(user);
    expect(screen.queryByTestId("sample-banner")).toBeNull();
  });
});

describe("live analysis", () => {
  it("sends the exact text (untrimmed) and renders all panels", async () => {
    const user = userEvent.setup();
    render(<App />);
    const text = `  ${SAMPLE_TEXT}  `;
    await liveAnalyse(user, text);
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body).toEqual({ text, project_type_override: null });
    for (const name of ["Original request", "Requirements", "Project brief", "Deliverables", "Questions for the client"]) {
      expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
    }
    expect(screen.getByTestId("request-text").textContent).toBe(text);
    expect(screen.getByRole("toolbar", { name: /brief actions/i })).toBeInTheDocument();
  });

  it("re-analyses with the chosen project type using the originally analysed text", async () => {
    const user = userEvent.setup();
    render(<App />);
    await liveAnalyse(user);
    const second = clone(liveResponse());
    second.project_type = "website";
    second.project_type_overridden = true;
    fetchMock.mockResolvedValueOnce(jsonResponse(second));
    fireEvent.change(screen.getByLabelText("Detected project type"), { target: { value: "website" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
      text: SAMPLE_TEXT,
      project_type_override: "website",
    });
    await waitFor(() => expect(screen.getByLabelText("Detected project type")).toHaveValue("website"));
    expect(screen.getByText("Set by you")).toBeInTheDocument();
  });

  it("asks before discarding edits when re-analysing", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<App />);
    await liveAnalyse(user);
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Project overview" }), { target: { value: "My edit" } });
    fireEvent.change(screen.getByLabelText("Detected project type"), { target: { value: "website" } });
    expect(confirm).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(1); // declined: nothing re-run, edit kept
    expect(screen.getByRole("textbox", { name: "Project overview" })).toHaveValue("My edit");
  });
});

describe("error and retry states", () => {
  const cases = [
    ["INVALID_INPUT", 422, /check your request text/i, false],
    ["RATE_LIMIT_EXCEEDED", 429, /too many requests/i, true],
    ["PROVIDER_TIMEOUT", 504, /timed out/i, true],
    ["PROVIDER_UNAVAILABLE", 503, /service unavailable/i, true],
    ["INVALID_MODEL_OUTPUT", 502, /couldn.t be validated/i, true],
  ];

  it.each(cases)("%s shows a distinct banner, no results and no sample fallback", async (code, status, title, retry) => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(apiError(code, "Safe server message", status, code === "RATE_LIMIT_EXCEEDED" ? { "Retry-After": "30" } : {}));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(title);
    expect(alert).toHaveTextContent("Safe server message");
    expect(within(alert).queryByRole("button", { name: "Retry" }) !== null).toBe(retry);
    expect(screen.queryByTestId("sample-banner")).toBeNull();
    expect(screen.queryByRole("heading", { name: /Confirmed \(/ })).toBeNull();
    expect(textbox()).toHaveValue("Build a website please"); // the user's text is preserved
  });

  it("shows the wait time on rate limits", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(apiError("RATE_LIMIT_EXCEEDED", "Slow down", 429, { "Retry-After": "30" }));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    expect(await screen.findByRole("alert")).toHaveTextContent("about 30 seconds");
  });

  it("network failure shows its own banner", async () => {
    const user = userEvent.setup();
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    expect(await screen.findByRole("alert")).toHaveTextContent(/can.t reach the server/i);
  });

  it("a malformed success payload is refused (validation failure banner, nothing rendered)", async () => {
    const user = userEvent.setup();
    const broken = liveResponse();
    broken.requirements[0].evidence[0].backend.verified = false; // CONFIRMED with an unverified quote
    fetchMock.mockResolvedValueOnce(jsonResponse(broken));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn.t be validated/i);
    expect(screen.queryByRole("heading", { name: /Confirmed \(/ })).toBeNull();
  });

  it("Retry re-submits to the live backend and then shows real results", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(apiError("PROVIDER_UNAVAILABLE", "Down", 503));
    fetchMock.mockResolvedValueOnce(jsonResponse(liveResponse()));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    await screen.findByRole("heading", { name: /Confirmed \(4\)/ });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).text).toBe("Build a website please");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByTestId("sample-banner")).toBeNull();
  });

  it("a failed re-analysis keeps the previous verified results and offers Retry", async () => {
    const user = userEvent.setup();
    render(<App />);
    await liveAnalyse(user);
    fetchMock.mockResolvedValueOnce(apiError("PROVIDER_TIMEOUT", "Too slow", 504));
    fireEvent.change(screen.getByLabelText("Detected project type"), { target: { value: "web_app" } });
    expect(await screen.findByRole("alert")).toHaveTextContent(/timed out/i);
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Confirmed \(4\)/ })).toBeInTheDocument();
  });

  it("dismiss hides the banner", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(apiError("INTERNAL_ERROR", "Oops", 500));
    render(<App />);
    fireEvent.change(textbox(), { target: { value: "Build a website please" } });
    await user.click(submitBtn());
    await user.click(await screen.findByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("editing and copying", () => {
  const loadSample = async (user) => {
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    await screen.findByRole("heading", { name: /Confirmed \(4\)/ });
  };

  it("inline edits flow into the copied plain-text brief and 'Copied!' appears", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Project overview" }), { target: { value: "Custom overview text" } });
    fireEvent.change(screen.getByLabelText("Confirmed scope item 1"), { target: { value: "Marketing website (edited)" } });
    await user.click(screen.getByRole("button", { name: "Remove To be confirmed item 3" }));
    await user.click(screen.getByRole("button", { name: "+ Add proposed scope item" }));
    await user.type(screen.getByLabelText("Confirmed scope item 5"), "Extra scope");

    await user.click(screen.getByRole("button", { name: /copy brief/i }));
    await user.click(screen.getByRole("menuitem", { name: "Plain text" }));
    expect(await screen.findByText("Copied!")).toBeInTheDocument();
    const copied = await navigator.clipboard.readText();
    expect(copied).toContain("Custom overview text");
    expect(copied).toContain("- Marketing website (edited)");
    expect(copied).toContain("- Extra scope");
    expect(copied).not.toContain("Product categories and catalogue size: not stated");
    expect(copied).toContain("Draft for human review. Not a contract or a client-approved agreement.");
  });

  it("copies Markdown from the same menu", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    await user.click(screen.getByRole("button", { name: /copy brief/i }));
    await user.click(screen.getByRole("menuitem", { name: "Markdown" }));
    const copied = await navigator.clipboard.readText();
    expect(copied).toMatch(/^# Project brief/);
    expect(copied).toContain("## To be confirmed");
  });

  it("closes the copy menu with Escape", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    await user.click(screen.getByRole("button", { name: /copy brief/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("Copy questions yields clean numbered plain text in priority order, including edits", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    await user.click(screen.getByRole("button", { name: "+ Add question" }));
    const added = screen.getAllByRole("textbox", { name: /Question \d+ text/ }).find((el) => el.value === "");
    await user.type(added, "Who owns the domain?");
    await user.click(screen.getAllByRole("button", { name: "Copy questions" })[0]);
    expect(await screen.findByText("Copied!")).toBeInTheDocument();
    const lines = (await navigator.clipboard.readText()).split("\n");
    expect(lines[0]).toBe("1. What is the expected delivery date or project duration, and are there fixed delivery milestones?");
    expect(lines.every((l, i) => l.startsWith(`${i + 1}. `))).toBe(true);
    expect(lines.some((l) => l.endsWith("Who owns the domain?"))).toBe(true);
    expect(lines.join("\n")).not.toMatch(/HIGH|MEDIUM|\bR\d+\b/);
  });

  it("questions are sorted HIGH to LOW with text badges and linked requirement ids", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    const items = within(screen.getByRole("region", { name: "Questions for the client" })).getAllByRole("listitem");
    const order = items.map((li) => li.dataset.priority);
    expect(order).toEqual([...order].sort((a, b) => ({ HIGH: 0, MEDIUM: 1, LOW: 2 }[a] - { HIGH: 0, MEDIUM: 1, LOW: 2 }[b])));
    expect(within(items[0]).getByText("High priority")).toBeInTheDocument();
    expect(within(items[0]).getByRole("button", { name: /Show requirement R6/ })).toBeInTheDocument();
  });

  it("deliverables: separate confirmed vs suggested lists; checkable; add only suggested", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    const confirmed = screen.getByRole("region", { name: "Deliverables" });
    expect(within(confirmed).getByText("Confirmed deliverables")).toBeInTheDocument();
    expect(within(confirmed).getByText("Suggested - requires client approval")).toBeInTheDocument();
    const box = within(confirmed).getByRole("checkbox", { name: /Done: E-commerce website build/ });
    await user.click(box);
    expect(box).toBeChecked();
    expect(within(confirmed).queryByRole("button", { name: /add suggested/i })).toBeNull(); // view mode
    await user.click(screen.getByRole("button", { name: "Edit mode" }));
    await user.click(within(confirmed).getByRole("button", { name: "+ Add suggested item" }));
    expect(within(confirmed).getAllByLabelText("Deliverable text").some((i) => i.value === "")).toBe(true);
  });

  it("clicking a requirement title pins its highlight in the original request", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    await user.click(screen.getByRole("button", { name: "Login functionality" }));
    const mark = screen.getByTestId("request-text").querySelector('mark[data-covers~="R2"]');
    expect(mark.dataset.focused).toBe("true");
    expect(mark).toHaveAttribute("aria-pressed", "true");
  });

  it("never shows confidence or accuracy percentages", async () => {
    const user = userEvent.setup();
    await loadSample(user);
    expect(document.body.textContent).not.toMatch(/\d\s?%|confidence|accuracy/i);
  });
});

describe("accessibility basics", () => {
  it("uses labelled landmarks, a single h1 and status icons that carry text", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Load Sample Request" }));
    await screen.findByRole("heading", { name: /Confirmed \(4\)/ });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getAllByRole("region").length).toBeGreaterThanOrEqual(5);
    expect(screen.getAllByText("Confirmed").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Unclear").length).toBeGreaterThan(0);
  });
});
