/**
 * Project workspace: the requirement register, proposed changes, criteria, tests and history.
 * Pure functions that return new objects. The analysis response is never mutated.
 */
import { uid } from "./draft.js";

const now = () => new Date().toISOString();
const norm = (s) => s.trim().toLowerCase().replace(/\s+/g, " ");
const log = (ws, action, detail) => ({ ...ws, updatedAt: now(), audit: [...ws.audit, { at: now(), action, detail }].slice(-200) });
const nextKey = (requirements) => `R${Math.max(0, ...requirements.map((r) => Number(r.key.slice(1)) || 0)) + 1}`;
const quotesOf = (r) => (r.evidence || []).filter((e) => e.backend?.verified).map((e) => e.backend.matched_text || e.quote);
const fromAnalysis = (r, key = r.id) => ({
  key, rid: r.id, title: r.title, description: r.description || null, status: r.status, quotes: quotesOf(r),
  removed: false, changed: false, inLatest: true,
  versions: [{ at: now(), title: r.title, status: r.status, quotes: quotesOf(r), source: "Analysis of the client request" }],
});

export function createWorkspace(response) {
  return {
    version: 1, id: uid("p"), updatedAt: now(),
    requirements: response.requirements.map((r) => fromAnalysis(r)),
    messages: [], proposals: [], criteria: [], tests: [], gaps: [], statements: [], audit: [],
  };
}

/** Bring a newer (reviewed) analysis into the register without overwriting human-approved changes. */
export function syncWorkspace(ws, response) {
  const unmatched = [...response.requirements];
  const take = (title) => {
    const i = unmatched.findIndex((r) => norm(r.title) === norm(title));
    return i < 0 ? null : unmatched.splice(i, 1)[0];
  };
  let changed = false;
  const requirements = ws.requirements.map((item) => {
    const match = take(item.versions[0].title);
    if (!match) {
      if (!item.inLatest || item.rid === null) return item;
      changed = true;
      return { ...item, rid: null, inLatest: false };
    }
    const quotes = quotesOf(match);
    const same = item.rid === match.id && item.inLatest && (item.changed || (item.status === match.status && JSON.stringify(item.quotes) === JSON.stringify(quotes)));
    if (same) return item;
    changed = true;
    if (item.changed) return { ...item, rid: match.id, inLatest: true };
    return { ...item, rid: match.id, inLatest: true, status: match.status, quotes, versions: [...item.versions, { at: now(), title: match.title, status: match.status, quotes, source: "Re-analysis" }] };
  });
  for (const r of unmatched) {
    changed = true;
    const key = requirements.some((q) => q.key === r.id) ? nextKey(requirements) : r.id;
    requirements.push(fromAnalysis(r, key));
  }
  return changed ? log({ ...ws, requirements }, "analysis_synced", "Register updated from the reviewed analysis") : ws;
}

export const activeRequirements = (ws) => ws.requirements.filter((r) => !r.removed);
/** Only verified or human-approved items feed criteria and tests. */
export const testableRequirements = (ws) => activeRequirements(ws).filter((r) => r.status === "CONFIRMED");

export function addMessage(ws, text, mode, proposals) {
  const id = uid("m");
  const next = {
    ...ws,
    messages: [...ws.messages, { id, at: now(), text, mode }],
    proposals: [...ws.proposals, ...proposals.map((p) => ({ ...p, id: uid("c"), messageId: id, decision: "pending", duplicate: ws.proposals.some((q) => norm(q.instruction) === norm(p.instruction)) }))],
  };
  return log(next, "message_checked", `${proposals.length} proposed change(s)`);
}

/** What an approval would touch, using recorded links only. No cost or time is ever estimated. */
export function impactOf(ws, response, proposal, targetKey = proposal.target_key) {
  const target = ws.requirements.find((r) => r.key === targetKey);
  const info = response.intelligence || { edges: [] };
  const keyOfRid = (rid) => ws.requirements.find((r) => r.rid === rid)?.key || rid;
  const deliverables = target?.rid ? response.deliverables.filter((d) => d.requirement_id === target.rid).map((d) => d.item) : [];
  const seen = new Set(target?.rid ? [target.rid] : []);
  const dependents = [];
  const indirect = [];
  let frontier = target?.rid ? [{ rid: target.rid, inferred: false }] : [];
  for (let depth = 0; frontier.length; depth += 1) {
    const found = [];
    for (const node of frontier) {
      for (const e of info.edges || []) {
        if (e.relation !== "depends_on" || e.target !== node.rid || seen.has(e.source)) continue;
        seen.add(e.source);
        const inferred = Boolean(e.inferred || node.inferred);
        found.push({ rid: e.source, inferred });
        (depth ? indirect : dependents).push({ key: keyOfRid(e.source), title: ws.requirements.find((r) => r.rid === e.source)?.title || e.source, inferred });
      }
    }
    frontier = found;
  }
  const tasks = [...ws.criteria, ...ws.tests].filter((x) => x.requirementKey === targetKey).map((x) => x.id);
  const text = [...(proposal.topics || []), target?.title || "", proposal.normalized].join(" ").toLowerCase();
  const values = proposal.values || [];
  const flags = [];
  if (values.some((v) => v.kind === "money") || /budget/.test(text)) flags.push("Budget commitment may change. Requires review; no estimate is made.");
  if (values.some((v) => ["date", "relative_date", "duration"].includes(v.kind)) || /deadline/.test(text)) flags.push("Project deadline may change. Requires review; no estimate is made.");
  if (proposal.type === "addition") flags.push("Scope expands, so budget and timeline need review.");
  if (proposal.type === "removal") flags.push("Scope shrinks. Check anything that relied on this item.");
  if (proposal.type === "contradiction") flags.push("Conflicts with the current record. Ask the client which applies.");
  return { deliverables, dependents, indirect, tasks, flags };
}

export function clarificationQuestion(proposal) {
  return proposal.previous
    ? `About “${proposal.previous}”: you wrote “${proposal.instruction}”. Should we change what we agreed, and if so, exactly how?`
    : `You wrote “${proposal.instruction}”. Could you confirm exactly what you need?`;
}

export const needsTarget = (type) => type === "removal" || type === "modification" || type === "contradiction";

/** Record a reviewer's decision. Only "approved" alters the register. */
export function decide(ws, proposalId, decision, { targetKey, wording, meaningConfirmed, type } = {}) {
  const found = ws.proposals.find((p) => p.id === proposalId);
  if (!found || !["pending", "clarify"].includes(found.decision)) return ws;
  // The reviewer may correct the detected type; the original detection is kept.
  const proposal = type && type !== found.type ? { ...found, type, detectedType: found.type } : found;
  if (decision === "approved" && proposal.type === "unclassified") return ws;
  const key = targetKey === undefined ? proposal.target_key : targetKey || null;
  const stamp = (extra) => ({ ...ws, proposals: ws.proposals.map((p) => (p.id === proposalId ? { ...proposal, decision, decidedAt: now(), ...extra } : p)) });
  const seq = 1 + Math.max(0, ...ws.proposals.map((p) => p.seq || 0));
  if (decision !== "approved") return log(stamp({ seq }), `change_${decision}`, proposal.instruction);
  if (proposal.confidence === "uncertain" && !meaningConfirmed) return ws;
  if (needsTarget(proposal.type) && !key) return ws;

  const before = ws.requirements.find((r) => r.key === key);
  // What Undo needs to put things back.
  const flags = (list) => list.filter((x) => x.requirementKey === key).map((x) => ({ id: x.id, stale: x.stale, review: x.review }));
  const undo = { previous: before ? { ...before, versions: undefined } : null, criteria: flags(ws.criteria), tests: flags(ws.tests) };
  const next = stamp({ target_key: key, meaningConfirmed: Boolean(meaningConfirmed), seq, undo, appliedKey: before ? key : nextKey(ws.requirements) });
  const source = `Approved ${proposal.type} from a client message`;
  const title = (wording || "").trim();
  const existing = next.requirements.find((r) => r.key === key);
  let requirements;
  if (!existing) {
    const item = { key: nextKey(next.requirements), rid: null, title: title || proposal.instruction, description: null, status: "CONFIRMED", quotes: [proposal.instruction], removed: false, changed: true, inLatest: true };
    requirements = [...next.requirements, { ...item, versions: [{ at: now(), title: item.title, status: item.status, quotes: item.quotes, source }] }];
    next.proposals = next.proposals.map((p) => (p.id === proposalId ? { ...p, resulting: { title: item.title } } : p));
    return log({ ...next, requirements }, "change_approved", `${item.key} added`);
  }
  const removed = proposal.type === "removal";
  const updated = {
    ...existing,
    title: removed ? existing.title : title || existing.title,
    status: removed ? existing.status : "CONFIRMED",
    description: title && title !== existing.title ? null : existing.description,
    quotes: proposal.type === "clarification" || proposal.type === "addition" ? [...existing.quotes, proposal.instruction] : [proposal.instruction],
    removed, changed: true,
  };
  updated.versions = [...existing.versions, { at: now(), title: updated.title, status: removed ? "REMOVED" : updated.status, quotes: [proposal.instruction], source }];
  requirements = next.requirements.map((r) => (r.key === key ? updated : r));
  next.proposals = next.proposals.map((p) => (p.id === proposalId ? { ...p, resulting: { title: updated.title } } : p));
  // Downstream records must be re-checked against the new wording.
  const stale = (x) => (x.requirementKey === key ? { ...x, stale: true, review: "pending" } : x);
  return log({ ...next, requirements, criteria: next.criteria.map(stale), tests: next.tests.map(stale) }, "change_approved", `${key} ${removed ? "removed" : "updated"}`);
}

/** Approvals are undone newest first for each requirement. */
export function canUndo(ws, proposal) {
  if (!proposal || proposal.decision === "pending") return false;
  if (proposal.decision !== "approved") return true;
  return Boolean(proposal.undo) && !ws.proposals.some((p) => p.decision === "approved" && p.appliedKey === proposal.appliedKey && p.seq > proposal.seq);
}

export function undoDecision(ws, proposalId) {
  const proposal = ws.proposals.find((p) => p.id === proposalId);
  if (!canUndo(ws, proposal)) return ws;
  const reopened = ws.proposals.map((p) => (p.id === proposalId ? { ...p, decision: "pending", decidedAt: undefined, undo: undefined, appliedKey: undefined, resulting: undefined } : p));
  if (proposal.decision !== "approved") return log({ ...ws, proposals: reopened }, "decision_undone", proposal.instruction);

  const { previous, criteria, tests } = proposal.undo;
  const key = proposal.appliedKey;
  const requirements = ws.requirements.map((r) => {
    if (r.key !== key) return r;
    const restored = previous ? { ...previous } : { ...r, removed: true, changed: false, withdrawn: true };
    const version = { at: now(), title: restored.title, status: previous ? (restored.removed ? "REMOVED" : restored.status) : "REMOVED", quotes: restored.quotes, source: "Approval undone" };
    return { ...restored, rid: r.rid, inLatest: r.inLatest, versions: [...r.versions, version] };
  });
  // Anything generated after the approval no longer matches the wording, so mark it outdated.
  const restore = (list, saved) => list.map((x) => {
    if (x.requirementKey !== key) return x;
    const old = saved.find((s) => s.id === x.id);
    return old ? { ...x, stale: old.stale, review: old.review } : { ...x, stale: true, review: "pending" };
  });
  return log({ ...ws, requirements, proposals: reopened, criteria: restore(ws.criteria, criteria), tests: restore(ws.tests, tests) }, "approval_undone", `${key}`);
}

/** Replace generated items for `keys`, keeping anything a person approved or edited (unless outdated). */
export function mergeGenerated(ws, result, keys) {
  const keep = (x) => !keys.includes(x.requirementKey) || (!x.stale && (x.edited || x.review === "approved"));
  // Replaced items that a person had worked on stay in the archive.
  const worked = (x) => x.edited || x.review !== "pending" || (x.run && x.run !== "not_run") || x.notes;
  const archive = [...(ws.archive || []), ...[...ws.criteria, ...ws.tests].filter((x) => !keep(x) && worked(x))].slice(-100);
  const criteria = ws.criteria.filter(keep);
  const tests = ws.tests.filter(keep);
  const unique = (list, id) => {
    let candidate = id;
    for (let n = 2; list.some((x) => x.id === candidate); n += 1) candidate = `${id}-v${n}`;
    return candidate;
  };
  const ids = {};
  for (const c of result.criteria) {
    const same = criteria.find((x) => x.requirementKey === c.requirement_key && x.generated === c.text);
    if (same) { ids[c.id] = same.id; continue; }
    ids[c.id] = unique(criteria, c.id);
    criteria.push({ id: ids[c.id], requirementKey: c.requirement_key, text: c.text, generated: c.text, measurable: c.measurable, origin: c.origin, evidence: c.evidence, given: c.given || "", when: c.when || "", then: c.then || "", version: versionOf(ws, c.requirement_key), review: "pending", edited: false, stale: false });
  }
  for (const t of result.tests) {
    const signature = `${t.type}|${t.scenario}`;
    if (tests.some((x) => x.requirementKey === t.requirement_key && x.signature === signature)) continue;
    tests.push({ id: unique(tests, t.id), signature, requirementKey: t.requirement_key, criterionId: ids[t.criterion_id] || t.criterion_id, type: t.type, scenario: t.scenario, preconditions: t.preconditions, steps: t.steps, expected: t.expected, origin: t.origin, evidence: t.evidence, version: versionOf(ws, t.requirement_key), review: "pending", run: "not_run", notes: "", edited: false, stale: false });
  }
  const gaps = [...ws.gaps.filter((g) => !keys.includes(g.requirement_key)), ...result.gaps];
  return log({ ...ws, criteria, tests, gaps, archive }, "tests_generated", `${keys.length} requirement(s)`);
}

const versionOf = (ws, key) => ws.requirements.find((r) => r.key === key)?.versions.length || 1;

export function updateItem(ws, collection, id, patch) {
  const edit = "text" in patch || "scenario" in patch || "expected" in patch || "steps" in patch;
  const items = ws[collection].map((x) => (x.id === id ? { ...x, ...patch, ...(edit ? { edited: true, review: "pending", ...(collection === "tests" ? { run: "not_run" } : {}) } : {}), ...(patch.review === "approved" ? { stale: false } : {}) } : x));
  const next = { ...ws, [collection]: items };
  // A changed success condition also resets the results of the tests that check it.
  if (edit && collection === "criteria") next.tests = next.tests.map((t) => (t.criterionId === id ? { ...t, run: "not_run", review: "pending" } : t));
  return "review" in patch || "run" in patch ? log(next, `${collection}_${patch.review || patch.run}`, id) : { ...next, updatedAt: now() };
}

export function coverage(ws) {
  return testableRequirements(ws).map((r) => {
    const criteria = ws.criteria.filter((c) => c.requirementKey === r.key && c.review !== "rejected");
    const tests = ws.tests.filter((t) => t.requirementKey === r.key && t.review !== "rejected");
    const approved = tests.filter((t) => t.review === "approved" && !t.stale).length;
    return {
      key: r.key, title: r.title, criteria: criteria.length, tests: tests.length, approved,
      types: [...new Set(tests.map((t) => t.type))],
      state: !tests.length ? "untested" : approved ? "covered" : "awaiting review",
      incomplete: criteria.some((c) => !c.measurable),
    };
  });
}

/** Extra section for copied and printed briefs. Empty when nothing has been approved. */
export function appendix(ws) {
  if (!ws) return "";
  const changes = ws.proposals.filter((p) => p.decision === "approved");
  const criteria = ws.criteria.filter((c) => c.review === "approved" && !c.stale);
  const lines = [];
  if (changes.length) lines.push("", "Approved changes since analysis (approved by the reviewer, not signed off by the client):", ...changes.map((p) => `- ${p.target_key || "New"} ${p.type}: “${p.instruction}”`));
  if (criteria.length) lines.push("", "Approved acceptance criteria:", ...criteria.map((c) => `- ${c.id} [${c.requirementKey}] ${c.text}`));
  return lines.join("\n");
}
