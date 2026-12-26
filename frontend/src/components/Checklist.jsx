import React, { useState } from "react";
import { SUGGESTED_LABEL } from "../lib/constants.js";
import { uid, verifiedDeliverable } from "../lib/draft.js";
import { Badge, Button, Panel, inputClass } from "./ui.jsx";

function Row({ item, editing, onChange, onRemove, onFocusRequirement, autoFocus }) {
  return (
    <li className="flex flex-wrap items-center gap-2">
      <input
        type="checkbox"
        checked={item.checked}
        onChange={(e) => onChange({ ...item, checked: e.target.checked })}
        aria-label={`Done: ${item.text || "untitled item"}`}
        className="h-4 w-4 rounded border-slate-400"
      />
      {editing ? (
        <input
          type="text"
          value={item.text}
          onChange={(e) => onChange({ ...item, text: e.target.value })}
          aria-label="Deliverable text"
          autoFocus={autoFocus}
          className={`${inputClass} flex-1`}
        />
      ) : (
        <span className={`flex-1 text-sm ${item.checked ? "text-slate-500 line-through" : "text-slate-900"}`}>
          {item.text}
        </span>
      )}
      {item.originalTag === "confirmed" && !verifiedDeliverable(item) && <Badge tone="amber">Edited — requires review</Badge>}
      {item.requirementId ? (
        <button
          type="button"
          onClick={() => onFocusRequirement(item.requirementId)}
          className="min-h-6 min-w-8 rounded bg-slate-100 px-1.5 text-xs font-medium text-indigo-700 underline hover:bg-indigo-100"
          aria-label={`Show requirement ${item.requirementId}`}
        >
          {item.requirementId}
        </button>
      ) : null}
      {editing ? (
        <Button variant="danger" onClick={onRemove} aria-label={`Remove ${item.text || "item"}`}>
          Remove
        </Button>
      ) : null}
    </li>
  );
}

export function Checklist({ deliverables, onChange, editing, onFocusRequirement }) {
  const [newId, setNewId] = useState(null);
  const confirmed = deliverables.filter(d => editing ? d.originalTag === "confirmed" : verifiedDeliverable(d));
  const suggested = deliverables.filter(d => editing ? d.originalTag !== "confirmed" : !verifiedDeliverable(d));

  const replace = (next) => onChange(deliverables.map((d) => (d.id === next.id ? next : d)));
  const remove = (id) => onChange(deliverables.filter((d) => d.id !== id));
  // Users can only ADD suggested items: "confirmed" is reserved for verified requirements.
  const addSuggested = () => {
    const id = uid("d");
    setNewId(id);
    onChange([...deliverables, { id, text: "", tag: "suggested", requirementId: null, checked: false }]);
  };

  const renderRows = (items) =>
    items.map((d) => (
      <Row
        key={d.id}
        item={d}
        editing={editing}
        onChange={replace}
        onRemove={() => remove(d.id)}
        onFocusRequirement={onFocusRequirement}
        autoFocus={d.id === newId}
      />
    ));

  return (
    <Panel id="panel-deliverables" title="Deliverables" subtitle="Tick items off as you plan the work.">
      <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
        <section aria-labelledby="deliv-confirmed" className="rounded-lg border border-emerald-200 p-3">
          <h3 id="deliv-confirmed" className="mb-2 flex items-center gap-2 text-sm font-semibold text-emerald-900">
            <Badge tone="emerald" icon={"\u2713"}>Confirmed</Badge>
            {editing ? "Original confirmed deliverable drafts" : "Confirmed deliverables"}
          </h3>
          {confirmed.length ? (
            <ul className="space-y-2">{renderRows(confirmed)}</ul>
          ) : (
            <p className="text-sm text-slate-500">No confirmed deliverables.</p>
          )}
        </section>

        <section aria-labelledby="deliv-suggested" className="rounded-lg border border-dashed border-amber-500 bg-amber-50/50 p-3">
          <h3 id="deliv-suggested" className="mb-1 flex flex-wrap items-center gap-2 text-sm font-semibold text-amber-900">
            <Badge tone="amber" icon={"\u2606"}>{SUGGESTED_LABEL}</Badge>
          </h3>
          <p className="mb-2 text-xs text-amber-900">Proposed by us, not requested by the client. Do not treat as agreed scope.</p>
          {suggested.length ? (
            <ul className="space-y-2">{renderRows(suggested)}</ul>
          ) : (
            <p className="text-sm text-slate-500">No suggested deliverables.</p>
          )}
          {editing ? (
            <Button className="mt-3" onClick={addSuggested}>
              + Add suggested item
            </Button>
          ) : null}
        </section>
      </div>
    </Panel>
  );
}
