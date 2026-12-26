import React, { useState } from "react";
import { sortQuestions } from "../lib/format.js";
import { uid } from "../lib/draft.js";
import { Badge, Button, Panel, inputClass } from "./ui.jsx";

const PRIORITY = {
  HIGH: { tone: "rose", icon: "\u25B2", label: "High" },
  MEDIUM: { tone: "sky", icon: "\u25C6", label: "Medium" },
  LOW: { tone: "slate", icon: "\u25BC", label: "Low" },
};

export function QuestionList({ questions, onChange, editing, onFocusRequirement, onCopy }) {
  const [newId, setNewId] = useState(null);
  const sorted = sortQuestions(questions);

  const replace = (next) => onChange(questions.map((q) => (q.id === next.id ? next : q)));
  const remove = (id) => onChange(questions.filter((q) => q.id !== id));
  const add = () => {
    const id = uid("q");
    setNewId(id);
    onChange([...questions, { id, text: "", priority: "MEDIUM", requirementIds: [] }]);
  };

  return (
    <Panel
      id="panel-questions"
      title="Questions for the client"
      subtitle="Highest priority first. Each is linked to the requirement it clears up."
      actions={
        <Button onClick={onCopy} disabled={sorted.every((q) => !q.text.trim())}>
          Copy questions
        </Button>
      }
    >
      {sorted.length === 0 ? <p className="text-sm text-slate-500">No questions.</p> : null}
      <ol className={`grid gap-3 ${editing ? "" : "lg:grid-cols-2"}`}>
        {sorted.map((q, i) => {
          const p = PRIORITY[q.priority];
          return (
            <li key={q.id} className="rounded-lg border border-slate-200 p-3" data-priority={q.priority}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-slate-900">{i + 1}.</span>
                <Badge tone={p.tone} icon={p.icon}>
                  {p.label} priority
                </Badge>
                {q.requirementIds.map((rid) => (
                  <button
                    key={rid}
                    type="button"
                    onClick={() => onFocusRequirement(rid)}
                    aria-label={`Show requirement ${rid}`}
                    className="min-h-6 min-w-8 rounded bg-slate-100 px-1.5 text-xs font-medium text-indigo-700 underline hover:bg-indigo-100"
                  >
                    {rid}
                  </button>
                ))}
                {editing ? (
                  <div className="ml-auto flex items-center gap-2">
                    <label className="text-xs text-slate-700">
                      <span className="sr-only">Priority for question {i + 1}</span>
                      <select
                        value={q.priority}
                        onChange={(e) => replace({ ...q, priority: e.target.value })}
                        aria-label={`Priority for question ${i + 1}`}
                        className="rounded border border-slate-300 bg-white px-1.5 py-1 text-xs"
                      >
                        <option value="HIGH">High</option>
                        <option value="MEDIUM">Medium</option>
                        <option value="LOW">Low</option>
                      </select>
                    </label>
                    <Button variant="danger" onClick={() => remove(q.id)} aria-label={`Remove question ${i + 1}`}>
                      Remove
                    </Button>
                  </div>
                ) : null}
              </div>
              {editing ? (
                <textarea
                  value={q.text}
                  onChange={(e) => replace({ ...q, text: e.target.value })}
                  aria-label={`Question ${i + 1} text`}
                  autoFocus={q.id === newId}
                  rows={2}
                  className={`${inputClass} mt-2`}
                />
              ) : (
                <p className="mt-2 text-sm text-slate-900">{q.text}</p>
              )}
            </li>
          );
        })}
      </ol>
      {editing ? (
        <Button className="mt-3" onClick={add}>
          + Add question
        </Button>
      ) : null}
    </Panel>
  );
}
