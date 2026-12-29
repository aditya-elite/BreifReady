/** Saved projects live only in this browser. Every storage access can fail and is guarded. */
import { assertValidResponse } from "../api/analyze.js";

const KEY = "briefready.projects.v1";
const MAX_PROJECTS = 20;

export function parseProject(data) {
  const ws = data?.workspace;
  const lists = ["requirements", "messages", "proposals", "criteria", "tests", "gaps", "statements", "audit"];
  if (data?.format !== "briefready-project" || typeof data.result?.text !== "string" || ws?.version !== 1 || typeof ws.id !== "string" || !lists.every((k) => Array.isArray(ws[k]))) throw new Error("This is not a BriefReady project file.");
  if (ws.requirements.some((r) => typeof r?.key !== "string" || typeof r.title !== "string" || !Array.isArray(r.versions) || !r.versions.length || !Array.isArray(r.quotes))) throw new Error("The project file is damaged.");
  const strings = (v) => Array.isArray(v) && v.every((x) => typeof x === "string");
  if (ws.criteria.some((c) => typeof c?.id !== "string" || typeof c.text !== "string" || !strings(c.evidence)) || ws.tests.some((t) => typeof t?.id !== "string" || typeof t.scenario !== "string" || !strings(t.steps) || !strings(t.preconditions) || !strings(t.evidence)) || ws.proposals.some((p) => typeof p?.instruction !== "string")) throw new Error("The project file is damaged.");
  assertValidResponse(data.result.response);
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
