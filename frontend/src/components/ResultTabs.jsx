import React from "react";

export const RESULT_TABS = [
  ["requirements", "Requirements"],
  ["brief", "Brief"],
  ["questions", "Questions"],
  ["deliverables", "Deliverables"],
  ["changes", "Changes"],
  ["scope", "Current scope"],
  ["tests", "Tests"],
  ["languages", "Languages"],
  ["advanced", "Advanced"],
];

export function ResultTabs({ active, onSelect }) {
  // Standard tab keyboard pattern: arrows, Home and End move between tabs.
  const onKeyDown = (e) => {
    const i = RESULT_TABS.findIndex(([id]) => id === active);
    const last = RESULT_TABS.length - 1;
    const next = { ArrowRight: i === last ? 0 : i + 1, ArrowLeft: i === 0 ? last : i - 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const id = RESULT_TABS[next][0];
    onSelect(id);
    document.getElementById(`tab-${id}`)?.focus();
  };

  return (
    <div role="tablist" aria-label="Results" onKeyDown={onKeyDown} className="sticky top-0 z-10 -mx-4 flex gap-1 overflow-x-auto border-b border-slate-200 bg-slate-50/95 px-4 py-2 backdrop-blur sm:-mx-6 sm:px-6">
      {RESULT_TABS.map(([id, label]) => {
        const selected = id === active;
        return (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={selected}
            aria-controls={`view-${id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onSelect(id)}
            className={`shrink-0 rounded-lg px-3 py-2 text-xs font-semibold [overflow-wrap:normal] sm:text-sm ${selected ? "bg-indigo-600 text-white shadow-sm" : "text-slate-700 hover:bg-indigo-100 hover:text-indigo-800"}`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

/** One tab's content. Stays mounted when hidden, so edits and ticks are never lost. */
export function TabView({ id, active, children }) {
  
  return (
    <div role="tabpanel" id={`view-${id}`} aria-labelledby={`tab-${id}`} className={id === active ? "" : "hidden"}>
      <div className="space-y-5">{children}</div>
    </div>
  );
}
