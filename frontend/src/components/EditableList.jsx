import React, { useState } from "react";
import { uid } from "../lib/draft.js";
import { Button, inputClass } from "./ui.jsx";

/**
 * A list of text items that is read-only by default and inline-editable in edit mode.
 * Items are { id, text }. All text is rendered as React text nodes / input values.
 */
export function EditableList({ label, items, editing, onChange, emptyText, addLabel = "Add item", tone = "" }) {
  const [focusId, setFocusId] = useState(null);

  const update = (id, text) => onChange(items.map((it) => (it.id === id ? { ...it, text } : it)));
  const remove = (id) => onChange(items.filter((it) => it.id !== id));
  const add = () => {
    const id = uid("i");
    setFocusId(id);
    onChange([...items, { id, text: "" }]);
  };

  if (!editing) {
    const visible = items.filter((it) => it.text.trim());
    if (visible.length === 0) return <p className="text-sm text-slate-500">{emptyText}</p>;
    return (
      <ul className={`list-disc space-y-1 pl-5 text-sm text-slate-800 ${tone}`} aria-label={label}>
        {visible.map((it) => (
          <li key={it.id}>{it.text}</li>
        ))}
      </ul>
    );
  }

  return (
    <div>
      <ul className="space-y-2" aria-label={label}>
        {items.map((it, i) => (
          <li key={it.id} className="flex flex-col items-end gap-1 sm:flex-row sm:items-start sm:gap-2">
            <input
              type="text"
              value={it.text}
              onChange={(e) => update(it.id, e.target.value)}
              aria-label={`${label} ${i + 1}`}
              autoFocus={it.id === focusId}
              className={inputClass}
            />
            <Button variant="danger" onClick={() => remove(it.id)} aria-label={`Remove ${label} ${i + 1}`}>
              Remove
            </Button>
          </li>
        ))}
      </ul>
      {items.length === 0 ? <p className="mb-2 text-sm text-slate-500">{emptyText}</p> : null}
      <Button className="mt-2" onClick={add}>
        + {addLabel}
      </Button>
    </div>
  );
}
