import { API_BASE_URL, REQUEST_TIMEOUT_MS } from "../lib/constants.js";

const UNREACHABLE = "Could not reach the analysis service. Check your connection and try again.";
const RETRY_STATUS = new Set([502, 503, 504]);
export const RETRY_DELAY_MS = 800;

/**
 * One retry for a dropped connection or a gateway error (a sleeping host). Never for time-outs or rate limits,
 * and never for AI requests: the first one may have reached the provider, so a repeat could be billed twice.
 */
async function send(path, body, signal) {
  const last = body.mode === "ai" ? 0 : 1;
  for (let attempt = 0; ; attempt += 1) {
    try {
      const response = await fetch(`${API_BASE_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal, credentials: "omit" });
      if (attempt >= last || !RETRY_STATUS.has(response.status)) return response;
    } catch (err) {
      if (attempt >= last || signal.aborted) throw err;
    }
    await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    if (signal.aborted) throw new DOMException("aborted", "AbortError");
  }
}

async function post(path, body, cancel) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const stop = () => controller.abort();
  if (cancel?.aborted) stop();
  else cancel?.addEventListener("abort", stop, { once: true });
  try {
    let response;
    try {
      if (controller.signal.aborted) throw new DOMException("aborted", "AbortError");
      response = await send(path, body, controller.signal);
    } catch (err) {
      if (cancel?.aborted) throw new Error("Cancelled. Nothing was changed.");
      throw new Error(err?.name === "AbortError" ? "This took too long. Please try again." : UNREACHABLE);
    }
    const data = await response.json().catch(() => null);
    if (cancel?.aborted) throw new Error("Cancelled. Nothing was changed.");
    if (response.status === 404) throw new Error("The backend is running an older version without this feature. Stop it, then start it again from the updated backend folder.");
    if (response.status === 429) {
      const wait = Number.parseInt(response.headers?.get?.("Retry-After") ?? "", 10);
      throw new Error(`${data?.error?.message || "Too many requests."}${Number.isFinite(wait) ? ` Try again in about ${wait} second${wait === 1 ? "" : "s"}.` : ""}`);
    }
    if (!response.ok) throw new Error(data?.error?.message || "Something went wrong. Please try again.");
    if (!data) throw new Error("The service returned an unexpected response.");
    return data;
  } finally {
    clearTimeout(timer);
    cancel?.removeEventListener("abort", stop);
  }
}

const unexpected = () => new Error("The service returned an unexpected response, so nothing was changed.");

const TYPES = new Set(["addition", "modification", "removal", "clarification", "contradiction", "unclassified"]);

export async function reconcileMessage(text, requirements, mode, signal) {
  const data = await post("/changes/reconcile", {
    text, mode,
    requirements: requirements.slice(0, 80).map((r) => ({ key: r.key, title: r.title.slice(0, 600), status: r.status, quotes: r.quotes.slice(-8) })),
  }, signal);
  // Evidence must be the client's own words at the stated position.
  const keys = new Set(requirements.map((r) => r.key));
  const strings = (v) => Array.isArray(v) && v.every((x) => typeof x === "string");
  if (!Array.isArray(data.proposals) || data.proposals.some((p) => typeof p?.instruction !== "string" || text.slice(p.start, p.end) !== p.instruction
    || !TYPES.has(p.type) || (p.target_key != null && !keys.has(p.target_key)) || !strings(p.ambiguities) || typeof p.normalized !== "string")) throw unexpected();
  return data.proposals;
}

export async function interpretText(text) {
  const data = await post("/language/interpret", { text, mode: "rules" });
  if (!Array.isArray(data.statements) || data.statements.some((s) => text.slice(s.start, s.end) !== s.original)) throw unexpected();
  return data.statements;
}

export async function generateTests(requirements, mode, signal) {
  const data = await post("/tests/generate", {
    mode,
    requirements: requirements.slice(0, 80).map((r) => ({ key: r.key, title: r.title.slice(0, 600), description: r.description?.slice(0, 600) || null, evidence: r.quotes.slice(-8) })),
  }, signal);
  const known = new Set(requirements.map((r) => r.key));
  if (![data.criteria, data.tests, data.gaps].every((list) => Array.isArray(list) && list.every((x) => known.has(x?.requirement_key)))) throw unexpected();
  return data;
}
