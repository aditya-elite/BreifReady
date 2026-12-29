/** Saved projects live only in this browser. Every storage access can fail and is guarded. */
import { assertEvidence, assertValidResponse } from "../api/analyze.js";

const KEY = "briefready.projects.v1";
const MAX_PROJECTS = 20;

const damaged = (what) => { throw new Error(`The project file is damaged (${what}).`); };
const isText = (v) => typeof v === "string" && v.length <= 20000;
const texts = (v) => Array.isArray(v) && v.every(isText);
const optionalText = (v) => v == null || isText(v);
const oneOf = (...allowed) => (v) => allowed.includes(v);
const isStatus = oneOf("CONFIRMED", "UNCLEAR", "MISSING");
const isType = oneOf("addition", "modification", "removal", "clarification", "contradiction", "unclassified");
const isReview = oneOf("pending", "approved", "rejected");

/** A project file comes from outside, so everything the app later renders or acts on is checked here. */
export function parseProject(data) {
  const ws = data?.workspace;
  const lists = ["requirements", "messages", "proposals", "criteria", "tests", "gaps", "statements", "audit"];
  if (data?.format !== "briefready-project" || typeof data.result?.text !== "string" || ws?.version !== 1 || typeof ws.id !== "string" || !lists.every((k) => Array.isArray(ws[k]))) throw new Error("This is not a BriefReady project file.");
  if (lists.some((k) => ws[k].length > 5000 || ws[k].some((x) => !x || typeof x !== "object"))) damaged("lists");

  const keys = new Set();
  for (const r of ws.requirements) {
    if (!isText(r.key) || keys.has(r.key) || !isText(r.title) || !isStatus(r.status) || !texts(r.quotes) || !Array.isArray(r.versions) || !r.versions.length) damaged("requirements");
    if (r.versions.some((v) => !isText(v?.title) || !isText(v.status) || !texts(v.quotes) || !isText(v.source))) damaged("requirement history");
    keys.add(r.key);
  }
  if (ws.messages.some((m) => !isText(m.text))) damaged("messages");
  for (const p of ws.proposals) {
    if (!isText(p.id) || !isText(p.instruction) || !isType(p.type) || !oneOf("pending", "approved", "rejected", "clarify")(p.decision) || !texts(p.ambiguities ?? []) || !texts(p.previous_evidence ?? []) || !optionalText(p.normalized) || !optionalText(p.reason) || !optionalText(p.previous)) damaged("changes");
    if (p.target_key != null && !keys.has(p.target_key)) damaged("changes");
    if (p.undo && (!Array.isArray(p.undo.criteria) || !Array.isArray(p.undo.tests))) damaged("changes");
  }
  if (ws.criteria.some((c) => !isText(c.id) || !isText(c.text) || !texts(c.evidence) || !isReview(c.review))) damaged("criteria");
  if (ws.tests.some((t) => !isText(t.id) || !isText(t.scenario) || !isText(t.expected) || !texts(t.steps) || !texts(t.preconditions) || !texts(t.evidence) || !isReview(t.review) || !oneOf("not_run", "passed", "failed", "blocked")(t.run ?? "not_run"))) damaged("tests");
  if (ws.gaps.some((g) => !isText(g.message) || !optionalText(g.question))) damaged("test gaps");
  if (ws.statements.some((s) => !isText(s.original) || !isText(s.normalized) || !texts(s.ambiguities) || !texts(s.possible_interpretations) || !Array.isArray(s.values))) damaged("language readings");
  if (ws.audit.some((a) => !isText(a.action) || !optionalText(a.detail))) damaged("history");

  assertEvidence(assertValidResponse(data.result.response), data.result.text);
  // A quote is evidence only if the client wrote it: it must be in the request or in a recorded message.
  const written = [data.result.text, ...ws.messages.map((m) => m.text), ...(Array.isArray(data.sources) ? data.sources.map((x) => String(x?.text ?? "")) : [])];
  if (ws.requirements.some((r) => r.status === "CONFIRMED" && r.quotes.some((q) => !written.some((t) => t.includes(q))))) damaged("evidence does not match the client's words");
  return data;
}

export function listProjects() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "[]").filter((p) => { try { return parseProject(p); } catch { return false; } });
  } catch {
    return [];
  }
}

function write(projects) {
  try {
    localStorage.setItem(KEY, JSON.stringify(projects));
    return true;
  } catch {
    return false;
  }
}

export const makeProject = (result, workspace, draft, sources, history = {}) => ({ format: "briefready-project", name: result.text.trim().slice(0, 60), savedAt: new Date().toISOString(), result, workspace, draft, sources, revisionLog: (history.revisionLog || []).slice(-4), comparison: history.comparison || null });
export const saveProject = (project) => write([project, ...listProjects().filter((p) => p.workspace.id !== project.workspace.id)].slice(0, MAX_PROJECTS));
export const deleteProject = (id) => write(listProjects().filter((p) => p.workspace.id !== id));
