import { describe, expect, it, vi } from "vitest";
import { AnalyzeError, analyzeRequest, assertValidResponse } from "../api/analyze.js";
import { apiError, clone, jsonResponse, liveResponse } from "./fixtures.js";

const call = (fetchImpl, extra = {}) =>
  analyzeRequest({ text: "Build a website please", fetchImpl, baseUrl: "http://api.test", timeoutMs: 1000, ...extra });

const rejectsWith = async (promise, kind) => {
  const err = await promise.then(
    () => null,
    (e) => e,
  );
  expect(err).toBeInstanceOf(AnalyzeError);
  expect(err.kind).toBe(kind);
  return err;
};

describe("analyzeRequest", () => {
  it("posts the exact text untouched plus the override", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(jsonResponse(liveResponse()));
    const text = "  Build \u{1F600} a site\t\n";
    await analyzeRequest({ text, projectTypeOverride: "ecommerce", fetchImpl, baseUrl: "http://api.test" });
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("http://api.test/analyze");
    expect(JSON.parse(init.body)).toEqual({ text, project_type_override: "ecommerce" });
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("omit");
  });

  it("returns the validated response", async () => {
    const data = await call(vi.fn().mockResolvedValue(jsonResponse(liveResponse())));
    expect(data.schema_version).toBe("1.1");
  });

  it.each([
    ["INVALID_INPUT", 422, "invalid_input", false],
    ["RATE_LIMIT_EXCEEDED", 429, "rate_limit", true],
    ["PROVIDER_TIMEOUT", 504, "timeout", true],
    ["PROVIDER_UNAVAILABLE", 503, "provider_unavailable", true],
    ["INVALID_MODEL_OUTPUT", 502, "invalid_model_output", true],
    ["INTERNAL_ERROR", 500, "internal", true],
  ])("maps %s to %s (retryable=%s)", async (code, status, kind, retryable) => {
    const err = await rejectsWith(call(vi.fn().mockResolvedValue(apiError(code, "Server says no", status))), kind);
    expect(err.message).toBe("Server says no");
    expect(err.retryable).toBe(retryable);
  });

  it("reads Retry-After on rate limits", async () => {
    const err = await rejectsWith(
      call(vi.fn().mockResolvedValue(apiError("RATE_LIMIT_EXCEEDED", "Slow down", 429, { "Retry-After": "42" }))),
      "rate_limit",
    );
    expect(err.retryAfterSeconds).toBe(42);
  });

  it("maps non-JSON error bodies and unknown statuses safely", async () => {
    await rejectsWith(call(vi.fn().mockResolvedValue(new Response("<html>boom</html>", { status: 500 }))), "internal");
    await rejectsWith(call(vi.fn().mockResolvedValue(new Response("nope", { status: 429 }))), "rate_limit");
  });

  it("maps fetch failures to a network error", async () => {
    await rejectsWith(call(vi.fn().mockRejectedValue(new TypeError("Failed to fetch"))), "network");
  });

  it("aborts after the client timeout and reports timeout", async () => {
    const fetchImpl = vi.fn((_, { signal }) => new Promise((_res, rej) => signal.addEventListener("abort", () => rej(new DOMException("x", "AbortError")))));
    const err = await rejectsWith(call(fetchImpl, { timeoutMs: 20 }), "timeout");
    expect(err.retryable).toBe(true);
  });

  it("reports a caller abort as cancelled, not as a timeout", async () => {
    const controller = new AbortController();
    const fetchImpl = vi.fn((_, { signal }) => new Promise((_res, rej) => signal.addEventListener("abort", () => rej(new DOMException("x", "AbortError")))));
    const p = call(fetchImpl, { signal: controller.signal, timeoutMs: 5000 });
    controller.abort();
    await rejectsWith(p, "cancelled");
  });

  it("treats an unparsable success body as a validation failure", async () => {
    await rejectsWith(call(vi.fn().mockResolvedValue(new Response("not json", { status: 200 }))), "invalid_model_output");
  });
});

describe("assertValidResponse (defence in depth)", () => {
  const bad = (mutate) => {
    const r = clone(liveResponse());
    mutate(r);
    expect(() => assertValidResponse(r)).toThrow(AnalyzeError);
  };

  it("accepts the sample", () => {
    expect(() => assertValidResponse(liveResponse())).not.toThrow();
  });

  it("rejects wrong schema version, missing arrays and non-objects", () => {
    bad((r) => (r.schema_version = "9"));
    bad((r) => delete r.questions);
    bad((r) => delete r.brief);
    expect(() => assertValidResponse(null)).toThrow(AnalyzeError);
    expect(() => assertValidResponse("x")).toThrow(AnalyzeError);
  });

  it("rejects a CONFIRMED item with an unverified quote", () => {
    bad((r) => (r.requirements[0].evidence[0].backend.verified = false));
  });

  it("rejects MISSING items that carry evidence", () => {
    bad((r) => {
      const m = r.requirements.find((x) => x.status === "MISSING");
      m.evidence = [{ quote: "x", backend: { verified: true } }];
    });
  });

  it("rejects dangling ids, duplicate ids and bad enums", () => {
    bad((r) => (r.questions[0].requirement_ids = ["R999"]));
    bad((r) => (r.deliverables[0].requirement_id = "R999"));
    bad((r) => (r.requirements[1].id = r.requirements[0].id));
    bad((r) => (r.requirements[0].status = "MAYBE"));
    bad((r) => (r.questions[0].priority = "URGENT"));
    bad((r) => (r.deliverables[0].tag = "optional"));
  });

  it("rejects a brief whose confirmed scope disagrees with the requirements", () => {
    bad((r) => r.brief.confirmed_scope.push("Smuggled-in scope"));
  });
});
