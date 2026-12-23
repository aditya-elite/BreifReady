import React, { useState } from "react";
import { Panel, Badge, Button, inputClass } from "./ui.jsx";

export function readiness(response) {
  const reqs = response.requirements || [];
  const confirmed = reqs.filter(r => r.status === "CONFIRMED").length;
  const conflicts = reqs.filter(r => r.is_contradiction).length;
  const high = (response.questions || []).filter(q => q.priority === "HIGH");
  return {confirmed, conflicts, high, status: !reqs.length ? "No requirements" : conflicts || high.length ? "Blocked by unresolved decisions" : confirmed !== reqs.length ? "Needs review" : "Ready for human review"};
}

export function ClarificationPanel({response, history, busy, sample, onSubmit}) {
  const [answers, setAnswers] = useState({});
  const [open, setOpen] = useState(false);
  const {confirmed, conflicts, high, status} = readiness(response);
  const questions = [...response.questions].sort((a,b) => ({HIGH:0,MEDIUM:1,LOW:2}[a.priority] - {HIGH:0,MEDIUM:1,LOW:2}[b.priority]));
  const filled = questions.filter(q => answers[q.id]?.trim());
  return <Panel id="panel-readiness" title="Project readiness" subtitle="Deterministic review gate — not a prediction or client approval." actions={<Badge tone={conflicts || high.length ? "rose" : "indigo"}>{status}</Badge>}>
    <div className="grid sm:grid-cols-3 gap-2">
      <div className="rounded-lg bg-emerald-50 p-3"><p className="text-xs">Source-supported items</p><strong>{confirmed}</strong></div>
      <div className="rounded-lg bg-amber-50 p-3"><p className="text-xs">High-priority questions</p><strong>{high.length}</strong></div>
      <div className="rounded-lg bg-rose-50 p-3"><p className="text-xs">Conflicts</p><strong>{conflicts}</strong></div>
    </div>
    {high.length > 0 && <ul className="my-3 space-y-1 text-sm text-slate-800">{high.slice(0,3).map(q=><li key={q.id}>• {q.text}</li>)}</ul>}
    <details className="mt-3 text-sm"><summary className="cursor-pointer font-medium">Source history ({history.length})</summary>{history.map((s,i)=><div key={i} className="mt-2"><b>{s.label}</b><p className="whitespace-pre-wrap rounded bg-slate-50 p-2">{s.text}</p></div>)}</details>
    {questions.length > 0 && <div className="mt-4"><Button onClick={()=>setOpen(!open)}>{open ? "Hide clarification form" : "Enter client answers"}</Button></div>}
    {open && <div className="mt-3 space-y-3">
      <p className="text-sm text-slate-600">Enter actual client statements with enough context to stand on their own (e.g., “Delivery deadline is 30 June”, not just “yes”). Answers remain separate sources. Reanalysis uses the selected analysis mode and never auto-confirms an edited item.</p>
      {questions.map(q=><label key={q.id} className="block text-sm"><span className="font-medium">{q.text}</span><textarea className={inputClass+" mt-1"} rows={2} value={answers[q.id] || ""} onChange={e=>setAnswers(a=>({...a,[q.id]:e.target.value}))} placeholder="Client's exact answer" /></label>)}
      {sample && <p className="text-sm text-amber-900">Sample results cannot be reanalysed. Start a live request to use client clarifications.</p>}
      <Button variant="primary" disabled={busy || sample || !filled.length} onClick={()=>onSubmit(filled.map(q=>({id:q.id,text:answers[q.id].trim()})))}>Reanalyse with {filled.length} client answer(s)</Button>
    </div>}
  </Panel>
}
