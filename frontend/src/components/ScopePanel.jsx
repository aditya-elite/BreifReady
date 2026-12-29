import React, { useState } from "react";
import { Panel, Badge, Button } from "./ui.jsx";
import { currentBrief, currentScope } from "../lib/current.js";
import { saveFile, scopeCsv } from "../lib/exports.js";

const TONE = { CONFIRMED: "emerald", UNCLEAR: "amber", MISSING: "rose" };
const COUNTS = [["confirmed", "Confirmed"], ["unclear", "Unclear"], ["missing", "Missing"], ["excluded", "Excluded"], ["changed", "Changed"], ["removed", "Removed"], ["pending", "Undecided changes"], ["rejected", "Rejected changes"], ["staleTests", "Outdated tests"]];

export function ScopePanel({ workspace, response }) {
  const scope = currentScope(workspace, response);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const kind = (r) => (r.excluded ? "EXCLUDED" : r.status);
  const [copied, setCopied] = useState("");
  const shown = scope.rows.filter((r) => (!status || kind(r) === status) && `${r.key} ${r.title} ${r.quotes.join(" ")}`.toLowerCase().includes(query.trim().toLowerCase()));
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(currentBrief(scope));
      setCopied("Current brief copied.");
    } catch {
      setCopied("Copying was blocked. Use Download brief instead.");
    }
  };
  return (
    <Panel id="panel-scope" title="Current scope" subtitle="The project as it stands: the first analysis plus every change you have approved. Undecided changes are not included.">
      <p role="status" className="text-sm font-semibold">{scope.readiness}</p>
      {scope.reasons.length > 0 && <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">{scope.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {COUNTS.map(([key, label]) => <div key={key} className="rounded-lg bg-slate-50 p-2"><dt className="text-xs text-slate-600">{label}</dt><dd className="text-xl font-semibold" data-testid={`count-${key}`}>{scope.counts[key]}</dd></div>)}
      </dl>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={copy}>Copy current brief</Button>
        <Button onClick={() => saveFile("briefready-current-brief.md", currentBrief(scope), "text/markdown")}>Download brief</Button>
        <Button onClick={() => saveFile("briefready-current-scope.csv", scopeCsv(scope), "text/csv")}>Export scope (CSV)</Button>
        <Button onClick={() => saveFile("briefready-current-scope.json", JSON.stringify({ format: "briefready-scope", ...scope }, null, 2), "application/json")}>Export scope (JSON)</Button>
      </div>
      <p role="status" className="mt-1 text-sm text-slate-600">{copied}</p>
      {scope.questions.length > 0 && (
        <details className="mt-2 text-sm"><summary className="cursor-pointer py-1 font-semibold">Open questions now ({scope.questions.length})</summary>
          <ul className="list-disc pl-5 text-slate-700">{scope.questions.map((q) => <li key={q}>{q}</li>)}</ul>
        </details>
      )}
      {scope.otherDeliverables.length > 0 && <p className="mt-2 text-sm text-slate-600">Suggested deliverables not tied to a requirement: {scope.otherDeliverables.join("; ")}.</p>}
      {scope.removed.length > 0 && <p className="mt-2 text-sm text-slate-600">Removed by an approved change: {scope.removed.join("; ")}.</p>}
      {scope.notApplicable.length > 0 && <p className="mt-2 text-sm text-slate-600">No longer applicable after a change: {scope.notApplicable.join("; ")}.</p>}
      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        <input type="search" aria-label="Search current requirements" placeholder="Search requirements" value={query} onChange={(e) => setQuery(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2" />
        <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2">
          <option value="">All statuses</option><option value="CONFIRMED">Confirmed</option><option value="UNCLEAR">Unclear</option><option value="EXCLUDED">Excluded</option><option value="MISSING">Missing</option>
        </select>
      </div>
      {!shown.length && <p className="mt-2 text-sm text-slate-600">Nothing matches.</p>}
      <ul className="mt-3 divide-y divide-slate-100">
        {shown.map((r) => (
          <li key={r.key} className="py-2 text-sm">
            <details>
              <summary className="cursor-pointer"><b>{r.key}</b> {r.title} <Badge tone={r.excluded ? "slate" : TONE[r.status]}>{kind(r).toLowerCase()}</Badge> {r.changed && <Badge tone="indigo">changed</Badge>} {r.stale > 0 && <Badge tone="rose">tests outdated</Badge>} {r.lostPrerequisite && <Badge tone="rose">depends on a removed item</Badge>}{r.changed && r.quotes.length > 0 && <span className="block pl-4 text-slate-600">Now: “{r.quotes.join("” “")}”</span>}</summary>
              <div className="mt-1 space-y-1 pl-4 text-slate-700">
                {r.quotes.map((q) => <p key={q}>“{q}”</p>)}
                <p>Deliverables: {r.deliverables.join("; ") || "none recorded"}</p>
                {r.dependsOn.length > 0 && <p>Depends on: {r.dependsOn.join(", ")}</p>}
                {r.questions.length > 0 && <p>Open questions: {r.questions.join(" ")}</p>}
                <p>Criteria: {r.criteria.join(", ") || "none"} · Tests: {r.tests.join(", ") || "none"}</p>
              </div>
            </details>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
