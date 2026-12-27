import React, { useState } from "react";
import { Panel, Button } from "./ui.jsx";
import { deleteProject, listProjects, parseProject } from "../lib/projects.js";

/** Projects saved in this browser, plus import of an exported project file. */
export function SavedProjects({ onOpen }) {
  const [projects, setProjects] = useState(listProjects);
  const [error, setError] = useState("");

  const importFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      if (file.size > 2_000_000) throw new Error("That file is too large.");
      onOpen(parseProject(JSON.parse(await file.text())));
    } catch (err) {
      setError(err instanceof SyntaxError ? "That file is not valid JSON." : err.message || "Could not open that file.");
    }
  };

  return (
    <Panel id="panel-saved" title="Saved projects" subtitle="Stored only in this browser.">
      {projects.length === 0 && <p className="text-sm text-slate-600">Nothing saved yet. After an analysis, choose “Save project”.</p>}
      <ul className="divide-y divide-slate-100">
        {projects.map((p) => (
          <li key={p.workspace.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
            <span className="min-w-0 flex-1"><span className="block truncate font-medium">{p.name}</span><span className="text-xs text-slate-500">{new Date(p.savedAt).toLocaleString()}</span></span>
            <Button onClick={() => onOpen(p)}>Open</Button>
            <Button variant="danger" onClick={() => { if (window.confirm("Delete this saved project?")) { deleteProject(p.workspace.id); setProjects(listProjects()); } }}>Delete</Button>
          </li>
        ))}
      </ul>
      <label className="mt-3 block text-sm">
        <span className="font-medium">Import a project file</span>
        <input type="file" accept="application/json,.json" onChange={importFile} className="mt-1 block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-slate-300 file:bg-white file:px-3 file:py-2 file:text-sm" />
      </label>
      {error && <p role="alert" className="mt-2 text-sm text-rose-700">{error}</p>}
    </Panel>
  );
}
