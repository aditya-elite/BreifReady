import React, { useEffect, useRef, useState } from "react";
import { Button } from "./ui.jsx";

export function ActionBar({ editing, onToggleEdit, onCopyBrief, onCopyQuestions, onReset, onPrint, onSave, onExportProject, toast }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    const onDown = (e) => wrapRef.current && !wrapRef.current.contains(e.target) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [open]);

  const choose = (format) => {
    setOpen(false);
    onCopyBrief(format);
  };

  return (
    <div role="toolbar" aria-label="Brief actions" className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      <Button
        variant={editing ? "primary" : "secondary"}
        onClick={onToggleEdit}
        aria-pressed={editing}
      >
        {editing ? "Done editing" : "Edit mode"}
      </Button>

      <div className="relative" ref={wrapRef}>
        <Button className="w-full" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}>
          Copy brief <span aria-hidden="true">{"\u25BE"}</span>
        </Button>
        {open ? (
          <div role="menu" aria-label="Copy brief as" className="absolute left-0 z-20 mt-1 w-44 rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
            <button role="menuitem" type="button" onClick={() => choose("text")} className="block w-full rounded px-3 py-2 text-left text-sm hover:bg-slate-100">
              Plain text
            </button>
            <button role="menuitem" type="button" onClick={() => choose("markdown")} className="block w-full rounded px-3 py-2 text-left text-sm hover:bg-slate-100">
              Markdown
            </button>
            <button role="menuitem" type="button" onClick={() => choose("json")} className="block w-full rounded px-3 py-2 text-left text-sm hover:bg-slate-100">Structured JSON (with evidence)</button>
          </div>
        ) : null}
      </div>

      <Button onClick={onCopyQuestions}>Copy questions</Button>
      {onPrint && <Button onClick={onPrint}>Print / Save PDF</Button>}
      {onSave && <Button onClick={onSave}>Save project</Button>}
      {onExportProject && <Button onClick={onExportProject}>Export project</Button>}
      <Button variant="secondary" className="col-span-2 sm:ml-auto" onClick={onReset}>
        Analyse another request
      </Button>

      <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex justify-center">
        {toast ? <span className={`rounded-lg px-4 py-2.5 text-sm font-medium text-white shadow-lg ${toast.ok ? "bg-slate-900" : "bg-rose-700"}`}>{toast.message}</span> : null}
      </div>
    </div>
  );
}
