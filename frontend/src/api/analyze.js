import { API_BASE_URL, REQUEST_TIMEOUT_MS } from "../lib/constants.js";
import { RETRY_DELAY_MS } from "./workspace.js";

/** Stable error kinds the UI renders distinct banners for. */
export const ERROR_KINDS = [
  "invalid_input",
  "rate_limit",
  "timeout",
  "provider_unavailable",
  "invalid_model_output",
  "network",
  "cancelled",
  "internal",
];

const CODE_TO_KIND = {
  INVALID_INPUT: "invalid_input",
  RATE_LIMIT_EXCEEDED: "rate_limit",
  PROVIDER_TIMEOUT: "timeout",
  PROVIDER_UNAVAILABLE: "provider_unavailable",
  INVALID_MODEL_OUTPUT: "invalid_model_output",
  INTERNAL_ERROR: "internal",
};

const RETRYABLE = new Set(["rate_limit", "timeout", "provider_unavailable", "invalid_model_output", "network", "internal"]);

export class AnalyzeError extends Error {
  constructor(kind, message, extra = {}) {
    super(message);
    this.name = "AnalyzeError";
    this.kind = kind;
    this.retryable = RETRYABLE.has(kind);
    this.retryAfterSeconds = extra.retryAfterSeconds ?? null;
    this.status = extra.status ?? null;
  }
}

const VALIDATION_MESSAGE =
  "The analysis came back in an unexpected format, so nothing is shown. Please try again.";

/**
 * Defence in depth: the backend already enforces these invariants. If anything is off we
 * refuse to render rather than show a partially trustworthy result.
 */
export function assertValidResponse(data) {
  const bad = () => {
    throw new AnalyzeError("invalid_model_output", VALIDATION_MESSAGE);
  };
  if (!data || typeof data !== "object" || data.schema_version !== "1.1") bad();
  if (!Array.isArray(data.requirements) || !Array.isArray(data.questions) || !Array.isArray(data.deliverables)) bad();
  const brief = data.brief;
  if (!brief || !Array.isArray(brief.confirmed_scope) || !Array.isArray(brief.to_be_confirmed)) bad();
  if (typeof brief.project_overview !== "string" || typeof data.project_type !== "string") bad();

  const ids = new Set();
  for (const r of data.requirements) {
    if (!r || typeof r.id !== "string" || ids.has(r.id) || typeof r.title !== "string") bad();
    ids.add(r.id);
    if (!["CONFIRMED", "UNCLEAR", "MISSING"].includes(r.status)) bad();
    if (r.status === "MISSING") {
      if (r.evidence !== null && r.evidence !== undefined) bad();
    } else {
      if (!Array.isArray(r.evidence) || r.evidence.length === 0) bad();
      for (const ev of r.evidence) {
        if (typeof ev?.quote !== "string" || typeof ev?.backend?.verified !== "boolean") bad();
      }
      // Nothing may sit in Confirmed unless every quote it shows is verified.
      if (r.status === "CONFIRMED" && r.evidence.some((ev) => ev.backend.verified !== true)) bad();
    }
  }
  if (JSON.stringify(data.requirements.filter(r=>r.status==="CONFIRMED").map(r=>r.title)) !== JSON.stringify(brief.confirmed_scope)) bad();
  for (const q of data.questions) {
    if (!Array.isArray(q.requirement_ids) || q.requirement_ids.some((id) => !ids.has(id))) bad();
    if (!["HIGH", "MEDIUM", "LOW"].includes(q.priority)) bad();
  }
  for (const d of data.deliverables) {
    if (!["confirmed", "suggested"].includes(d.tag)) bad();
    if (d.requirement_id != null && !ids.has(d.requirement_id)) bad();
  }
  if (data.intelligence != null) {
    const i = data.intelligence;
    if (typeof i.verification_mode !== "string" || !["requirements","constraints","nodes","edges","priorities","blockers"].every(k=>Array.isArray(i[k]))) bad();
    const graphIds = new Set(i.nodes.map(n=>n?.id));
    if (graphIds.size!==i.nodes.length || i.edges.some(e=>!graphIds.has(e?.source)||!graphIds.has(e?.target)||typeof e?.relation!=="string")) bad();
    if(i.constraints.some(c=>!ids.has(c?.requirement_id)||typeof c?.quote!=="string"||typeof c?.metric!=="string"||typeof c?.phase!=="string")) bad();
    if(i.requirements.some(r=>!ids.has(r?.requirement_id)||!Array.isArray(r?.actors)||["disposition","verification","phase"].some(k=>typeof r[k]!=="string"))) bad();
    if(i.priorities.some(r=>!Array.isArray(r?.affected_requirements))) bad();
  }
  return data;
}

/** For imported projects: every highlighted quote must be the client's own words at the stated position. */
export function assertEvidence(data, text) {
  for (const r of data.requirements) for (const { backend } of r.evidence || []) {
    const spans = [...(backend.occurrences || []), ...(backend.start == null ? [] : [backend])];
    if (backend.verified && spans.some((s) => text.slice(s.start, s.end) !== s.matched_text)) throw new AnalyzeError("invalid_model_output", VALIDATION_MESSAGE);
  }
  return data;
}

async function readErrorBody(response) {
  try {
    const body = await response.json();
    if (body?.error && typeof body.error.code === "string") return body.error;
  } catch {
    /* not JSON */
  }
  return null;
}

/**
 * POST /analyze with a client-side timeout.
 * @param {object} opts
 * @param {string} opts.text exact text to analyse (sent untouched)
 * @param {string|null} [opts.projectTypeOverride]
 * @param {AbortSignal} [opts.signal] caller-controlled cancellation
 * @returns {Promise<object>} a fully validated response
 * @throws {AnalyzeError}
 */
export async function analyzeRequest({
  text,
  projectTypeOverride = null,
  analysisMode = "provider",
  signal,
  timeoutMs = REQUEST_TIMEOUT_MS,
  baseUrl = API_BASE_URL,
  fetchImpl = (...args) => fetch(...args),
}) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  try {
    let response;
    const endpoint=analysisMode==="local_rules"?"/analyze/local":"/analyze";
    const send = () => fetchImpl(`${baseUrl}${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, project_type_override: projectTypeOverride }),
      signal: controller.signal,
      credentials: "omit",
    });
    try {
      // Local rules cost nothing to repeat, so a dropped connection or a waking server gets one more try.
      // AI analysis is never repeated automatically: it could be billed twice.
      if (analysisMode === "local_rules") {
        response = await send().catch((err) => {
          if (controller.signal.aborted) throw err;
          return null;
        });
        if (!response || [502, 503, 504].includes(response.status)) {
          await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
          if (controller.signal.aborted) throw new DOMException("aborted", "AbortError");
          response = await send();
        }
      } else {
        response = await send();
      }
    } catch (err) {
      if (err?.name === "AbortError") {
        if (timedOut) {
          throw new AnalyzeError("timeout", "The analysis took too long. Please try again.");
        }
        throw new AnalyzeError("cancelled", "The analysis was cancelled.");
      }
      throw new AnalyzeError(
        "network",
        "Could not reach the analysis service. It may be starting up: wait a minute, then retry. If it still fails, check your connection.",
      );
    }

    if (!response.ok) {
      const apiError = await readErrorBody(response);
      const kind = (apiError && CODE_TO_KIND[apiError.code]) || (response.status === 429 ? "rate_limit" : "internal");
      const retryAfter = Number.parseInt(response.headers?.get?.("Retry-After") ?? "", 10);
      throw new AnalyzeError(kind, apiError?.message || "Something went wrong. Please try again.", {
        status: response.status,
        retryAfterSeconds: Number.isFinite(retryAfter) ? retryAfter : null,
      });
    }

    let data;
    try {
      data = await response.json();
    } catch {
      throw new AnalyzeError("invalid_model_output", VALIDATION_MESSAGE);
    }
    const valid=assertValidResponse(data);
    if (valid.local_omissions != null) {
      const omissions=valid.local_omissions;
      const reasons=new Set(["unsupported_pattern","clause_too_long","requirement_limit","injection_like_text","duplicate_clause"]);
      if(valid.analysis_mode!=="local_rules" || !Array.isArray(omissions) || omissions.some(o=>!Number.isInteger(o?.start)||!Number.isInteger(o?.end)||o.start<0||o.end<=o.start||o.end>text.length||!reasons.has(o.reason)||text.slice(o.start,o.end)!==o.matched_text)) throw new AnalyzeError("invalid_model_output","Local coverage spans did not match the source.");
    }
    if(analysisMode==="local_rules" && valid.analysis_mode!=="local_rules") throw new AnalyzeError("invalid_model_output","Local mode response was not labelled as local rules.");
    if(analysisMode!=="local_rules" && valid.analysis_mode==="local_rules") throw new AnalyzeError("invalid_model_output","Unexpected local-mode response; no fallback was requested.");
    return valid;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener?.("abort", onExternalAbort);
  }
}
