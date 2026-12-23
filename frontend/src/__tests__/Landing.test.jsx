import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.jsx";

beforeEach(() => {
  window.location.hash = "";
  vi.stubGlobal("fetch", vi.fn());
});

describe("cover page", () => {
  it("is shown first, with the headline and no tool UI", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 2, name: /know exactly what the client asked for/i })).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByTestId("sample-banner")).toBeNull();
  });

  it("Start analysing opens the input form", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getAllByRole("button", { name: "Start analysing" })[0]);
    expect(screen.getByRole("textbox", { name: /paste the client/i })).toBeInTheDocument();
    expect(window.location.hash).toBe("#analyse");
  });

  it("See a sample opens results with the demo banner and makes no network call", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "See a sample" }));
    expect(await screen.findByTestId("sample-banner")).toHaveTextContent("Sample / demo data \u2014 not live AI analysis");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("the logo returns to the cover page", async () => {
    const user = userEvent.setup();
    window.location.hash = "#analyse";
    render(<App />);
    await user.click(screen.getByRole("button", { name: /back to home page/i }));
    expect(screen.getByRole("heading", { level: 2, name: /know exactly/i })).toBeInTheDocument();
  });

  it("makes no unverifiable claims (no stats or testimonials)", () => {
    render(<App />);
    expect(document.body.textContent).not.toMatch(/\d+\s?%|\d+\+? (users|teams|customers)|testimonial/i);
  });
});
