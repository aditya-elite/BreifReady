import React from "react";
import { projectTypeLabel } from "../lib/constants.js";
import { Badge, Panel } from "./ui.jsx";

/**
 * Before any change is approved the tiles describe the analysis. Afterwards they describe the project as it
 * stands now, and the original analysis is named as such. Neither ever comes from the editable draft.
 */
export function AnalysisSummary({ response, isSample, current }) {
  const reqs = response.requirements;
  const count = (s) => reqs.filter((r) => r.status === s && !r.is_exclusion).length;
  const original = {
    confirmed: count("CONFIRMED"), unclear: count("UNCLEAR"), missing: count("MISSING"),
    excluded: reqs.filter((r) => r.is_exclusion).length, conflicts: reqs.filter((r) => r.is_contradiction).length,
  };
  const needsReview = reqs.filter(
    (r) => r.status !== "MISSING" && !r.is_exclusion && ["needs_review", "partially_verified", "unverified"].includes(r.verification_status),
  ).length;
  const shown = current || original;
  const stat = (label, value, tone, span = "col-span-2") => (
    <div className={`rounded-lg border border-slate-200 bg-white px-3 py-2 sm:col-span-1 ${span}`}>
      <dt className="text-xs font-medium text-slate-600">{label}</dt>
      <dd className={`text-xl font-semibold ${tone}`}>{value}</dd>
    </div>
  );
  const alert = (value) => (value ? "text-rose-700" : "text-slate-700");
  return (
    <Panel
      id="panel-summary"
      title={current ? "Project as it stands now" : "Analysis summary"}
      subtitle={`${projectTypeLabel(response.project_type)} project${isSample ? " (sample data)" : ""}`}
      actions={response.project_type_overridden ? <Badge tone="indigo">Type set by you</Badge> : null}
    >
      <dl className="grid grid-cols-6 gap-2 sm:grid-cols-5" data-testid="summary-stats">
        {stat("Confirmed", shown.confirmed, "text-emerald-700")}
        {stat("Unclear", shown.unclear, "text-amber-700")}
        {stat("Missing", shown.missing, "text-slate-700")}
        {stat("Conflicts", shown.conflicts, alert(shown.conflicts), "col-span-3")}
        {current ? stat("Removed", current.removed, "text-slate-700", "col-span-3") : stat("Needs review", needsReview, alert(needsReview), "col-span-3")}
      </dl>
      {shown.excluded ? <p className="mt-2 text-sm text-slate-700">{shown.excluded} item(s) the client said they do not want.</p> : null}
      {response.prompt_injection_detected ? (
        <p role="note" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-2 text-sm text-rose-900">
          The request contains instructions aimed at the software. They were set aside and genuine requests next to them were kept.
          This lowers the risk of prompt injection but cannot remove it, so review the results.
        </p>
      ) : null}
      {current ? (
        <p role="status" data-testid="current-counts" className="mt-3 rounded-lg border border-indigo-200 bg-indigo-50 p-2 text-sm text-indigo-950">
          Includes {current.changed} approved change(s). The original analysis had <b>{original.confirmed}</b> confirmed, <b>{original.unclear}</b> unclear and <b>{original.missing}</b> missing; it is kept on the Requirements tab.
        </p>
      ) : null}
      <p className="mt-3 text-xs text-slate-600">
        Quotes are checked by code to exist in the request. A check that a quote really supports an item is
        conservative, not perfect: items flagged &ldquo;Needs review&rdquo; are worth a human look.
      </p>
    </Panel>
  );
}
