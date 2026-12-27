import { API_BASE_URL, REQUEST_TIMEOUT_MS } from "../lib/constants.js";

async function post(path, body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    let response;
    try {
      response = await fetch(`${API_BASE_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: controller.signal, credentials: "omit" });
    } catch (err) {
      throw new Error(err?.name === "AbortError" ? "This took too long. Please try again." : "Could not reach the analysis service. Check your connection and try again.");
    }
    const data = await response.json().catch(() => null);
    if (response.status === 404) throw new Error("The backend is running an older version without this feature. Stop it, then start it again from the updated backend folder.");
    if (!response.ok) throw new Error(data?.error?.message || "Something went wrong. Please try again.");
    if (!data) throw new Error("The service returned an unexpected response.");
    return data;
  } finally {
    clearTimeout(timer);
  }
}

const unexpected = () => new Error("The service returned an unexpected response, so nothing was changed.");

export async function reconcileMessage(text, requirements, mode) {
  const data = await post("/changes/reconcile", {
    text, mode,
    requirements: requirements.slice(0, 80).map((r) => ({ key: r.key, title: r.title.slice(0, 600), status: r.status, quotes: r.quotes.slice(-8) })),
  });
  // Evidence must be the client's own words at the stated position.
  if (!Array.isArray(data.proposals) || data.proposals.some((p) => text.slice(p.start, p.end) !== p.instruction)) throw unexpected();
  return data.proposals;
}

export async function interpretText(text) {
  const data = await post("/language/interpret", { text, mode: "rules" });
  if (!Array.isArray(data.statements) || data.statements.some((s) => text.slice(s.start, s.end) !== s.original)) throw unexpected();
  return data.statements;
}

export async function generateTests(requirements, mode) {
  const data = await post("/tests/generate", {
    mode,
    requirements: requirements.slice(0, 80).map((r) => ({ key: r.key, title: r.title.slice(0, 600), description: r.description?.slice(0, 600) || null, evidence: r.quotes.slice(-8) })),
  });
  if (![data.criteria, data.tests, data.gaps].every(Array.isArray)) throw unexpected();
  return data;
}
