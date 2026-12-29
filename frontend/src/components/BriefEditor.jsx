import React from "react";
import { DISCLAIMER, projectTypeLabel } from "../lib/constants.js";
import { EditableList } from "./EditableList.jsx";
import { verifiedScope } from "../lib/draft.js";
import { Badge, Panel, inputClass } from "./ui.jsx";

export function BriefEditor({ draft, onChange, editing, projectType }) {
  const set = (patch) => onChange({ ...draft, ...patch });
  return (
    <Panel
      id="panel-brief"
      title="Project brief"
      subtitle="Verified scope is separated from human proposals. Edits never become evidence."
      actions={<Badge tone="indigo">{projectTypeLabel(projectType)}</Badge>}
    >
      <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
        <section aria-labelledby="brief-overview" className="lg:-order-2 lg:col-span-2">
          <h3 id="brief-overview" className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-800">
            Project overview
          </h3>
          {editing ? (
            <textarea
              aria-label="Project overview"
              value={draft.overview}
              onChange={(e) => set({ overview: e.target.value })}
              rows={3}
              className={inputClass}
            />
          ) : (
            <p className="text-sm leading-6 text-slate-800">{draft.overview || "\u2014"}</p>
          )}
        </section>

        <section aria-labelledby="brief-scope" className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3">
          <h3 id="brief-scope" className="mb-2 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-emerald-900">
            <span aria-hidden="true">{"\u2713"}</span> {editing ? "Scope draft (edits become proposals)" : "Confirmed scope"}
          </h3>
          <EditableList
            label="Confirmed scope item"
            items={editing ? draft.scope : draft.scope.filter(verifiedScope)}
            editing={editing}
            onChange={(scope) => set({ scope })}
            emptyText="Nothing has been confirmed from the request yet."
            addLabel="Add proposed scope item"
          />
        </section>

        {draft.scope.some(i => !verifiedScope(i)) && (
          <section className="rounded-lg border border-amber-300 bg-amber-50 p-3 lg:order-last lg:col-span-2">
            <h3 className="text-sm font-bold text-amber-900">Human proposals — not verified or committed</h3>
            <ul className="list-disc pl-5 text-sm">{draft.scope.filter(i => !verifiedScope(i)).map(i => <li key={i.id}>{i.text}</li>)}</ul>
          </section>
        )}
        {draft.overview !== draft.originalOverview && <p className="text-sm text-amber-800 lg:order-last lg:col-span-2">Overview has been manually edited and requires review.</p>}
        {(draft.conflicts ?? []).length > 0 ? (
          <section aria-labelledby="brief-conflicts" className="lg:-order-1 lg:col-span-2 rounded-lg border-2 border-rose-500 bg-rose-50 p-3">
            <h3 id="brief-conflicts" className="mb-1 flex items-center gap-2 text-sm font-bold uppercase tracking-wide text-rose-900">
              <span aria-hidden="true">{"\u21C4"}</span> Conflicts in the request
            </h3>
            <p className="mb-2 text-xs text-rose-900">
              The request contradicts itself here. Both statements are kept; neither was chosen.
            </p>
            <EditableList
              label="Conflict"
              items={draft.conflicts}
              editing={editing}
              onChange={(conflicts) => set({ conflicts })}
              emptyText="No conflicts."
              addLabel="Add conflict"
            />
          </section>
        ) : null}

        {(draft.exclusions ?? []).length > 0 && (
          <section aria-labelledby="brief-excluded" className="rounded-lg border border-slate-300 bg-slate-50 p-3 lg:order-last lg:col-span-2">
            <h3 id="brief-excluded" className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-800">Excluded by the client</h3>
            <ul className="list-disc pl-5 text-sm text-slate-800">{draft.exclusions.map((i) => <li key={i.id}>{i.text}</li>)}</ul>
          </section>
        )}

        <section aria-labelledby="brief-tbc" className="rounded-lg border-2 border-amber-400 bg-amber-50 p-3">
          <h3 id="brief-tbc" className="mb-1 flex items-center gap-2 text-sm font-bold uppercase tracking-wide text-amber-900">
            <span aria-hidden="true">?</span> To be confirmed
          </h3>
          <p className="mb-2 text-xs text-amber-900">
            Unclear and missing items. These are <strong>not</strong> part of the scope until the client confirms them.
          </p>
          <EditableList
            label="To be confirmed item"
            items={draft.toBeConfirmed}
            editing={editing}
            onChange={(toBeConfirmed) => set({ toBeConfirmed })}
            emptyText="Nothing outstanding."
            addLabel="Add open item"
          />
        </section>
      </div>

      <footer className="mt-5 border-t border-slate-200 pt-3 text-sm font-medium text-slate-700">{DISCLAIMER}</footer>
    </Panel>
  );
}
