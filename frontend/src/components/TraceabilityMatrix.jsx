import React,{useState} from "react";
import {traceRows,traceCsv} from "../lib/traceability.js";
export function TraceabilityMatrix({response,onFocusRequirement,reviewed=true}){
  const [search,setSearch]=useState("");
  const [filter,setFilter]=useState("ALL");
  const rows=traceRows(response);
  const visible=rows.filter(r=>(filter==="ALL"||r.status===filter)&&(r.id+" "+r.title+" "+r.evidence.map(e=>e.quote).join(" ")).toLowerCase().includes(search.toLowerCase().trim()));
  function download(){
    const url=URL.createObjectURL(new Blob([traceCsv(visible)],{type:"text/csv;charset=utf-8;"}));
    const a=document.createElement("a");a.href=url;a.download="briefready-traceability.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <section aria-label="Requirement traceability matrix" className="space-y-3">
    <div className="flex flex-wrap items-end gap-3"><label className="block flex-1 text-sm font-medium">Search matrix<input className="mt-1 block w-full rounded border p-2" value={search} onChange={e=>setSearch(e.target.value)}/></label><label className="text-sm font-medium">Status<select className="mt-1 block rounded border p-2" value={filter} onChange={e=>setFilter(e.target.value)}>{["ALL","CONFIRMED","UNCLEAR","MISSING"].map(s=><option key={s}>{s}</option>)}</select></label><button type="button" disabled={!reviewed} className="rounded bg-indigo-700 px-3 py-2 text-sm text-white disabled:bg-slate-500" onClick={download}>Export visible rows (CSV)</button></div>
    <p className="text-sm text-slate-600">{visible.length} of {rows.length} requirements. Proposed criteria and inferred links are not client commitments.</p>
    <div className="overflow-x-auto" tabIndex={0} aria-label="Scrollable traceability table"><table className="w-full min-w-[1000px] border-collapse text-left text-xs"><thead className="bg-slate-100"><tr>{["Requirement","Evidence & verification","Dependencies","Deliverables","Questions","Acceptance proposal","Review"].map(x=><th key={x} scope="col" className="border p-2">{x}</th>)}</tr></thead><tbody>{visible.map(r=><tr key={r.id} className="align-top"><th scope="row" className="border p-2 font-medium"><button type="button" className="text-indigo-700 underline" onClick={()=>onFocusRequirement(r.id)}>{r.id} · {r.title}</button><p>{r.status}</p></th><td className="border p-2"><p>{r.verification}</p>{r.evidence.map((e,i)=><p key={i}>“{e.quote}” [{e.start}, {e.end})</p>)}{!r.evidence.length&&"No verified quote"}<details><summary>Checks performed</summary>{r.checks.map((c,i)=><p key={i}>{c.check} · {c.result}: {c.reason}</p>)}</details></td><td className="border p-2">{r.dependencies.map(d=><p key={d.id}>{d.id}{d.inferred?" (inferred)":""}</p>)}{!r.dependencies.length&&"None identified"}</td><td className="border p-2">{r.deliverables.map(d=><p key={d.id}>{d.id} · {d.item} ({d.tag})</p>)}{!r.deliverables.length&&"Not linked"}</td><td className="border p-2">{r.questions.map(q=><p key={q.id}>{q.id} · {q.text}</p>)}</td><td className="border p-2">{r.acceptance||"Not proposed"}{r.acceptance&&<p>Not approved</p>}</td><td className="border p-2">{r.review.replaceAll("_"," ")}</td></tr>)}</tbody></table>{!visible.length&&<p className="p-3 text-sm">No requirements match the filter.</p>}</div>
  </section>;
}
