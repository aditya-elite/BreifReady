import React from "react";

/** Rules run without any AI provider; AI sends the text to the configured provider. */
export function ModeSelect({ value, onChange }) {
  return (
    <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
      <span className="font-medium">Method</span>
      <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="rules">Built-in rules (no AI)</option>
        <option value="ai">AI provider (sends text)</option>
      </select>
    </label>
  );
}
