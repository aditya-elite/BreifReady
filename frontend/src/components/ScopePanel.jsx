import React from "react";
import { Panel, Badge, Button } from "./ui.jsx";
import { currentScope } from "../lib/current.js";
import { saveFile, scopeCsv } from "../lib/exports.js";

const TONE = { CONFIRMED: "emerald", UNCLEAR: "amber", MISSING: "rose" };
const COUNTS = [["confirmed", "Confirmed"], ["unclear", "Unclear"], ["missing", "Missing"], ["changed", "Changed"], ["removed", "Removed"], ["pending", "Undecided changes"], ["rejected", "Rejected changes"], ["staleTests", "Outdated tests"]];

export function ScopePanel({ workspace, response }) {
  const scope = currentScope(workspace, response);
  return (
    <Panel id="panel-scope" title="Current scope" subtitle="The analysis plus every change you have approved. The other tabs' baseline views describe the first analysis.">
      <p role="status" className="text-sm font-semibold">{scope.readiness}</p>
      {scope.reasons.length > 0 && <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">{scope.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {COUNTS.map(([key, label]) => <div key={key} className="rounded-lg bg-slate-50 p-2"><dt className="text-xs text-slate-600">{label}</dt><dd className="text-xl font-semibold" data-testid={`count-${key}`}>{scope.counts[key]}</dd></div>)}
      </dl>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={() => saveFile("briefready-current-scope.csv", scopeCsv(scope), "text/csv")}>Export scope (CSV)</Button>
        <Button onClick={() => saveFile("briefready-current-scope.json", JSON.stringify({ format: "briefready-scope", ...scope }, null, 2), "application/json")}>Export scope (JSON)</Button>
      </div>
      <ul className="mt-3 divide-y divide-slate-100">
        {scope.rows.map((r) => (
          <li key={r.key} className="py-2 text-sm">
            <details>
              <summary className="cursor-pointer"><b>{r.key}</b> {r.title} <Badge tone={TONE[r.status]}>{r.status.toLowerCase()}</Badge> {r.changed && <Badge tone="indigo">changed</Badge>} {r.stale > 0 && <Badge tone="rose">tests outdated</Badge>} {r.lostPrerequisite && <Badge tone="rose">depends on a removed item</Badge>}{r.changed && r.quotes.length > 0 && <span className="block pl-4 text-slate-600">Now: “{r.quotes.join("” “")}”</span>}</summary>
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
