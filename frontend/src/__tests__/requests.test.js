import { analyzeRequest } from "../api/analyze.js";
import { afterEach, describe, expect, it, vi } from "vitest";
import { generateTests, reconcileMessage } from "../api/workspace.js";

const ok = { ok: true, status: 200, json: async () => ({ criteria: [], tests: [], gaps: [] }) };
const fail = (status) => ({ ok: false, status, json: async () => ({ error: { message: `status ${status}` } }) });
const run = (signal) => generateTests([], "rules", signal);

afterEach(() => vi.unstubAllGlobals());

describe("request recovery", () => {
  it("retries a gateway error once", async () => {
    const fetch = vi.fn().mockResolvedValueOnce(fail(503)).mockResolvedValueOnce(ok);
    vi.stubGlobal("fetch", fetch);
    await expect(run()).resolves.toMatchObject({ tests: [] });
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("gives up after the second failure", async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError("offline"));
    vi.stubGlobal("fetch", fetch);
    await expect(run()).rejects.toThrow("Could not reach");
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("does not retry a rate limit", async () => {
    const fetch = vi.fn().mockResolvedValue(fail(429));
    vi.stubGlobal("fetch", fetch);
    await expect(run()).rejects.toThrow("status 429");
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("can be cancelled", async () => {
    const cancel = new AbortController();
    vi.stubGlobal("fetch", vi.fn((url, { signal }) => new Promise((_, reject) => signal.addEventListener("abort", () => reject(new DOMException("x", "AbortError"))))));
    const pending = reconcileMessage("hello", [], "rules", cancel.signal);
    cancel.abort();
    await expect(pending).rejects.toThrow("Cancelled");
  });
});

describe("analysis requests", () => {
  const failing = () => vi.fn().mockRejectedValue(new TypeError("offline"));

  it("tries local analysis twice before reporting that the server cannot be reached", async () => {
    const fetchImpl = failing();
    await expect(analyzeRequest({ text: "We need a website", analysisMode: "local_rules", fetchImpl })).rejects.toMatchObject({ kind: "network" });
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("never repeats an AI analysis automatically", async () => {
    const fetchImpl = failing();
    await expect(analyzeRequest({ text: "We need a website", fetchImpl })).rejects.toMatchObject({ kind: "network" });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});
