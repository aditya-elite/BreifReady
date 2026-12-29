import React, { useState } from "react";
import { currentAnalysis, currentTraceCsv } from "../lib/currentAnalysis.js";
import { saveFile } from "../lib/exports.js";
import { DependencyGraph } from "./DependencyGraph.jsx";

export function CurrentIntelligencePanel({workspace, response, reviewed, onFocusScope}) {
  const data = currentAnalysis(workspace, response);
  const [tab, setTab] = useState("Traceability");
  const [search,setSearch] = useState("");
  const visible = data.rows.filter(r => `${r.key} ${r.title} ${r.quotes.join(" ")}`.toLowerCase().includes(search.trim().toLowerCase()));
  return <section aria-label="Current approved analysis" className="space-y-3 rounded-xl border border-slate-200 p-4">
    <h2 className="text-lg font-bold">Current approved analysis</h2>
    <p role="status" className="rounded bg-slate-50 p-2 text-sm font-semibold">{reviewed ? data.readiness : "Review candidate revision before exporting"}</p>
    {!!data.reasons.length && <details className="text-sm"><summary>Readiness reasons ({data.reasons.length})</summary><ul className="list-disc pl-5">{data.reasons.map(r => <li key={r}>{r}</li>)}</ul></details>}
    <p className="text-sm text-slate-600">Approved changes update this view. Follow-up evidence is reviewer-approved, not re-verified against the original message. Original evidence and offsets remain in the separate history view.</p>
    <div className="flex flex-wrap gap-2" aria-label="Current analysis sections">
      {["Traceability","Dependencies","Constraints"].map(s => <button key={s} type="button" aria-pressed={tab===s} onClick={()=>setTab(s)} className={`rounded-md border px-3 py-2 text-sm ${tab===s?"bg-indigo-700 text-white":"bg-white text-slate-800"}`}>{s}</button>)}
    </div>
    {tab==="Traceability" && <>
      <div className="flex flex-wrap items-end gap-2"><label className="min-w-0 flex-1 text-sm">Search current matrix<input className="mt-1 block w-full rounded border p-2" value={search} onChange={e=>setSearch(e.target.value)} /></label>
      <button type="button" disabled={!reviewed} className="rounded bg-indigo-700 px-3 py-2 text-sm text-white disabled:bg-slate-500" onClick={()=>saveFile("briefready-current-traceability.csv",currentTraceCsv(visible),"text/csv")}>Export current traceability (CSV)</button></div>
      <div className="overflow-x-auto" tabIndex={0} aria-label="Scrollable current traceability table"><table className="w-full min-w-[1040px] border-collapse text-left text-xs"><thead className="bg-slate-100"><tr>{["Requirement","Evidence and verification","Dependencies","Deliverables and questions","Acceptance criteria and tests"].map(label=><th key={label} className="border p-2" scope="col">{label}</th>)}</tr></thead><tbody>
        {visible.map(r=><tr key={r.key} className="align-top"><th scope="row" className="border p-2 font-medium">{r.key} · {r.title}<p>{r.excluded?"EXCLUDED BY CLIENT":r.status}</p></th>
          <td className="border p-2"><p>{r.verification}</p>{r.evidence.map((e,i)=><p key={i}>“{e.quote}” {e.start!=null?`[${e.start}, ${e.end})`:"(no original-message offset)"}</p>)}{!r.evidence.length&&"No quote recorded"}</td>
          <td className="border p-2">{r.dependencies.map(d=><p key={d.id}>{d.id}{d.inferred?" (inferred)":""}</p>)}{r.dependencyReviews.map((d,i)=><p key={i} className="text-amber-800">{d.target}: {d.reason}</p>)}{!r.dependencies.length&&!r.dependencyReviews.length&&"None identified"}</td>
          <td className="border p-2">{r.deliverables.map((d,i)=><p key={i}>{d}</p>)}{r.questions.map((q,i)=><p key={i}>Question: {q}</p>)}</td>
          <td className="border p-2">{r.acceptance.map(c=><p key={c.id}>{c.id} · {c.text} ({c.review}{c.stale?", outdated":""})</p>)}{r.testRecords.map(t=><p key={t.id}>{t.id} · {t.scenario} ({t.review}{t.stale?", outdated":""})</p>)}{!r.acceptance.length&&!r.testRecords.length&&"Not generated"}</td></tr>)}
      </tbody></table>{!visible.length&&<p className="p-2 text-sm">No matching requirements.</p>}</div>
    </>}
    {tab==="Dependencies" && <>
      <p className="text-sm text-slate-600">Only retained links from unchanged requirements appear in the graph. Changed or removed prerequisites are listed for review, not assumed to remain valid.</p>
      <DependencyGraph report={data.graph} requirements={data.rows.map(r=>({id:r.key,status:r.excluded?"EXCLUDED":r.status}))} onFocusRequirement={onFocusScope}/>
      {!!data.reviewLinks.length&&<ul className="space-y-2">{data.reviewLinks.map((e,i)=><li key={i} className="rounded border border-amber-300 bg-amber-50 p-2 text-sm"><strong>{e.source} {e.sourceTitle} → {e.target} {e.targetTitle}</strong><p>{e.reason}{e.inferred?" (original link was inferred)":""}</p></li>)}</ul>}
    </>}
    {tab==="Constraints" && <>
      <p className="text-sm text-slate-600">Typed checks below apply to unchanged source evidence only. Revised values are shown as client wording until re-verified by a new analysis.</p>
      {data.constraints.map(c=><div key={c.id} className="rounded border p-2 text-sm"><strong>{c.requirement_id} · {c.metric}</strong><p>{c.comparator} {c.canonical_value} {c.canonical_unit}</p><p>“{c.quote}”</p></div>)}
      {data.rows.filter(r=>r.changed).map(r=><div key={r.key} className="rounded border border-indigo-200 p-2 text-sm"><strong>{r.key} · {r.title}</strong><p>{r.quotes.join(" | ")} (approved follow-up; typed interpretation not rerun)</p></div>)}
      {!data.constraints.length&&!data.rows.some(r=>r.changed)&&<p className="text-sm">No recorded constraints.</p>}
    </>}
  </section>;
}
