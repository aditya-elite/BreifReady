/**
 * The change-impact report as one self-contained, printable HTML file.
 * Built from the project register only. It never estimates cost or time.
 */
import { clarificationQuestion, impactOf } from "./workspace.js";

const DECISIONS = { approved: "Approved", rejected: "Rejected", clarify: "Waiting for client", pending: "Not decided" };

/** Client text goes into an HTML file, so every value is escaped. */
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const quotes = (list) => (list?.length ? list.map((q) => `<blockquote>${esc(q)}</blockquote>`).join("") : "<p class=muted>No client quote recorded.</p>");
const list = (items) => `<ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`;
const when = (iso) => (iso ? new Date(iso).toLocaleString() : "");

/** What the change replaced (approved) or would replace (everything else). */
function before(ws, proposal) {
  if (proposal.decision === "approved") return proposal.undo?.previous || null;
  const item = ws.requirements.find((r) => r.key === proposal.target_key);
  return proposal.previous ? { key: proposal.target_key, title: proposal.previous, quotes: proposal.previous_evidence, status: item?.status } : null;
}

function after(ws, proposal) {
  if (proposal.decision !== "approved") return "No change made to the requirements.";
  if (proposal.type === "removal") return "Requirement removed from scope.";
  const item = proposal.resulting || ws.requirements.find((r) => r.key === proposal.appliedKey);
  return item ? `${proposal.appliedKey} ${item.title}` : "Not recorded.";
}

function section(ws, response, proposal, index) {
  const previous = before(ws, proposal);
  const key = proposal.decision === "approved" ? proposal.appliedKey : proposal.target_key;
  const impact = impactOf(ws, response, proposal, key || null);
  const links = [
    ...impact.flags,
    ...(impact.deliverables.length ? [`Deliverables: ${impact.deliverables.join("; ")}`] : []),
    ...(impact.direct.length ? [`Directly affected: ${impact.direct.map((d) => `${d.key} ${d.title}`).join("; ")}`] : []),
    ...(impact.inferred.length ? [`Possibly affected (inferred, check it): ${impact.inferred.map((d) => `${d.key} ${d.title}`).join("; ")}`] : []),
    ...(impact.criteria.length ? [`Acceptance criteria to re-check: ${impact.criteria.join(", ")}`] : []),
    ...(impact.tests.length ? [`Tests to re-check: ${impact.tests.join(", ")}`] : []),
  ];
  return `<section>
<h3>${index + 1}. <span>${esc(proposal.type)}</span>${key ? ` · ${esc(key)}` : ""} — ${DECISIONS[proposal.decision]}</h3>
<p class=muted>${esc([proposal.decidedAt && `Decided ${when(proposal.decidedAt)}`, `Wording: ${proposal.confidence === "clear" ? "clear" : "uncertain"}`, proposal.meaningConfirmed && "reviewer checked the meaning", proposal.detectedType && `type corrected from ${proposal.detectedType}`, proposal.source === "ai" && "AI interpretation"].filter(Boolean).join(" · "))}</p>
<div class=cols>
<div><h4>Original requirement and evidence</h4>${previous ? `<p>${esc(`${previous.key} ${previous.title}`)}</p>${quotes(previous.quotes)}` : "<p class=muted>Nothing recorded before this message.</p>"}</div>
<div><h4>New instruction (client's words)</h4>${quotes([proposal.instruction])}<p>Interpretation: ${esc(proposal.normalized)}</p></div>
</div>
<p><b>Result:</b> ${esc(after(ws, proposal))}</p>
<p><b>Why:</b> ${esc(proposal.reason)}</p>
${proposal.ambiguities?.length ? `<h4>Ambiguities noted</h4>${list(proposal.ambiguities)}` : ""}
<h4>Impact</h4>${list(links.length ? links : ["No recorded links. Review manually."])}
${proposal.decision === "clarify" ? `<p><b>Question for the client:</b> ${esc(clarificationQuestion(proposal))}</p>` : ""}
</section>`;
}

/** Open client questions, outdated criteria and tests, and the project's decision log. */
function outstanding(ws) {
  const open = ws.proposals.filter((p) => p.decision === "clarify" || (p.decision === "pending" && p.confidence === "uncertain")).map((p) => clarificationQuestion(p));
  const stale = [...ws.criteria, ...ws.tests].filter((x) => x.stale).map((x) => `${x.id} (${x.requirementKey})`);
  return `<h2>Outstanding questions</h2>${open.length ? list(open) : "<p>None from client messages.</p>"}
<h2>Outdated criteria and tests</h2>${stale.length ? list(stale) : "<p>None.</p>"}
<h2>History</h2>${ws.audit.length ? list(ws.audit.map((a) => `${when(a.at)} · ${a.action.replaceAll("_", " ")} · ${a.detail}`)) : "<p>None.</p>"}`;
}

export function impactReport(ws, response, date = new Date()) {
  const count = (d) => ws.proposals.filter((p) => p.decision === d).length;
  const register = ws.requirements.map((r) => `<tr><td>${esc(r.key)}</td><td>${esc(r.title)}</td><td>${r.removed ? "removed" : r.exclusion ? "excluded by client" : esc(r.status.toLowerCase())}</td><td>${r.quotes.map((q) => `“${esc(q)}”`).join("<br>")}</td></tr>`).join("");
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BriefReady change-impact report</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;color:#0f172a;max-width:860px;margin:0 auto;padding:24px 16px;overflow-wrap:anywhere}
h1{margin:0}h3{margin:0}h3 span{text-transform:capitalize}h4{margin:12px 0 4px}
section{border:1px solid #cbd5e1;border-radius:8px;padding:16px;margin:16px 0}
.cols{display:flex;flex-wrap:wrap;gap:16px}.cols>div{flex:1 1 280px}
blockquote{margin:4px 0;padding:6px 10px;border-left:3px solid #6366f1;background:#f8fafc}
.muted{color:#475569}table{width:100%;border-collapse:collapse}th,td{border:1px solid #cbd5e1;padding:6px;text-align:left;vertical-align:top}
@media print{body{padding:0}h3,h4{break-after:avoid}blockquote,tr{break-inside:avoid}}
</style></head><body>
<h1>Change-impact report</h1>
<p class=muted>BriefReady · generated ${esc(date.toLocaleString())}</p>
<p><b>${ws.proposals.length}</b> proposed change(s): ${count("approved")} approved, ${count("rejected")} rejected, ${count("clarify")} waiting for client, ${count("pending")} not decided.</p>
<p>Approvals were made by the reviewer and are not a client sign-off. Impact comes from links recorded in this project, as they stand when the report is generated. No cost or time is estimated.</p>
<h2>Changes</h2>
${ws.proposals.length ? ws.proposals.map((p, i) => section(ws, response, p, i)).join("\n") : "<p>No changes have been proposed.</p>"}
${outstanding(ws)}
<h2>Requirements as they stand now</h2>
<table><thead><tr><th>ID</th><th>Requirement</th><th>Status</th><th>Client's words</th></tr></thead><tbody>${register}</tbody></table>
</body></html>`;
}

export function downloadImpactReport(ws, response) {
  const url = URL.createObjectURL(new Blob([impactReport(ws, response)], { type: "text/html;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "briefready-change-impact-report.html";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
