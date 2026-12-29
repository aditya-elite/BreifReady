import React from "react";
import { projectTypeLabel } from "../lib/constants.js";
import { Badge, Panel } from "./ui.jsx";

/** Counts are derived from the response, never from the editable draft. */
export function AnalysisSummary({ response, isSample, current }) {
  const reqs = response.requirements;
  const count = (s) => reqs.filter((r) => r.status === s).length;
  const needsReview = reqs.filter(
    (r) => r.status !== "MISSING" && ["needs_review", "partially_verified", "unverified"].includes(r.verification_status),
  ).length;
  const conflicts = reqs.filter((r) => r.is_contradiction).length;
  const stat = (label, value, tone, span = "col-span-2") => (
    <div className={`rounded-lg border border-slate-200 bg-white px-3 py-2 sm:col-span-1 ${span}`}>
      <dt className="text-xs font-medium text-slate-600">{label}</dt>
      <dd className={`text-xl font-semibold ${tone}`}>{value}</dd>
    </div>
  );
  return (
    <Panel
      id="panel-summary"
      title="Analysis summary"
      subtitle={`${projectTypeLabel(response.project_type)} project${isSample ? " (sample data)" : ""}`}
      actions={response.project_type_overridden ? <Badge tone="indigo">Type set by you</Badge> : null}
    >
      <dl className="grid grid-cols-6 gap-2 sm:grid-cols-5" data-testid="summary-stats">
        {stat("Confirmed", count("CONFIRMED"), "text-emerald-700")}
        {stat("Unclear", count("UNCLEAR"), "text-amber-700")}
        {stat("Missing", count("MISSING"), "text-slate-700")}
        {stat("Conflicts", conflicts, conflicts ? "text-rose-700" : "text-slate-700", "col-span-3")}
        {stat("Needs review", needsReview, needsReview ? "text-rose-700" : "text-slate-700", "col-span-3")}
      </dl>
      {response.prompt_injection_detected ? (
        <p role="note" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-2 text-sm text-rose-900">
          The request contains instructions aimed at the AI. The analyzer was instructed to treat them as data. Prompt-injection
          defences reduce this risk but cannot remove it, so review the results.
        </p>
      ) : null}
      {current ? (
        <p role="status" data-testid="current-counts" className="mt-3 rounded-lg border border-indigo-200 bg-indigo-50 p-2 text-sm text-indigo-950">
          After approved changes: <b>{current.confirmed}</b> confirmed, <b>{current.unclear}</b> unclear, <b>{current.missing}</b> missing, <b>{current.removed}</b> removed. The tiles above are the original analysis.
        </p>
      ) : null}
      <p className="mt-3 text-xs text-slate-600">
        Quotes are checked by code to exist in the request. A check that a quote really supports an item is
        conservative, not perfect: items flagged &ldquo;Needs review&rdquo; are worth a human look.
      </p>
    </Panel>
  );
}
