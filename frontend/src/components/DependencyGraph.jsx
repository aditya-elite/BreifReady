import React,{useId,useState} from "react";
import {graphNeighborhood,dependencyCycles} from "../lib/graph.js";
export function DependencyGraph({report,requirements,onFocusRequirement}) {
  const [search,setSearch]=useState("");
  const [selected,setSelected]=useState(null);
  const marker=useId().replaceAll(":","");
  const graph=graphNeighborhood(report,selected,search);
  const cycles=dependencyCycles(report);
  const status=Object.fromEntries(requirements.map(r=>[r.id,r.is_contradiction?"CONFLICT":r.status]));
  const byId=Object.fromEntries(graph.nodes.map(n=>[n.id,n]));
  const positions={};
  const peers=graph.nodes.filter(n=>n.id!==graph.active);
  for(let i=0;i<peers.length;i++){const angle=2*Math.PI*i/Math.max(peers.length,1)-Math.PI/2;positions[peers[i].id]={x:320+242*Math.cos(angle),y:225+165*Math.sin(angle)};}
  positions[graph.active]={x:320,y:225};
  return <div className="space-y-3">{cycles.length>0&&<p className="rounded border border-amber-400 bg-amber-50 p-2 text-sm">Potential dependency cycle: {cycles.join(", ")}. Review inferred links.</p>}
    <label className="block text-sm font-medium">Find graph item<input className="mt-1 block w-full rounded border p-2" value={search} onChange={e=>{setSearch(e.target.value);setSelected(null);}} placeholder="Search requirement, question, or deliverable"/></label>
    <label className="block text-sm font-medium">Focus item<select className="mt-1 block w-full rounded border p-2" value={graph.active||""} onChange={e=>setSelected(e.target.value)}>{graph.matches.map(n=><option key={n.id} value={n.id}>{n.id} · {n.label}</option>)}</select></label>
    {graph.active && <svg viewBox="0 0 640 450" className="w-full rounded border bg-slate-50" aria-label="Dependency neighborhood diagram">
      <defs><marker id={marker} markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#64748b"/></marker></defs>
      {graph.edges.map((e,i)=>{const a=positions[e.source],b=positions[e.target];const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||1;return <line key={i} x1={a.x+dx*25/len} y1={a.y+dy*25/len} x2={b.x-dx*28/len} y2={b.y-dy*28/len} stroke="#64748b" strokeWidth="1.8" strokeDasharray={e.inferred?"6 4":undefined} markerEnd={`url(#${marker})`}/>;})}
      {graph.nodes.map(n=>{const p=positions[n.id],s=status[n.id];const fill=s==="CONFIRMED"?"#dcfce7":s==="CONFLICT"?"#fee2e2":s==="UNCLEAR"?"#fef3c7":"#e2e8f0";return <g key={n.id} role="button" tabIndex="0" aria-label={n.id+" "+n.label} onClick={()=>{setSelected(n.id);if(n.kind==="requirement")onFocusRequirement(n.id);}} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();setSelected(n.id);if(n.kind==="requirement")onFocusRequirement(n.id);}}}><title>{n.label}</title><circle cx={p.x} cy={p.y} r={n.id===graph.active?31:23} fill={fill} stroke={n.id===graph.active?"#4338ca":"#64748b"} strokeWidth="2"/><text x={p.x} y={p.y+4} textAnchor="middle" fontSize="12" fill="#0f172a">{n.id}</text></g>;})}
    </svg>}
    <p className="text-xs text-slate-600">Green: confirmed · amber: unclear · red: conflicting · gray: other items. Dashed links are inferred. {graph.omitted>0?`${graph.omitted} neighbors omitted by filter or diagram limit.`:""}</p>
    {byId[graph.active] && <p className="rounded bg-slate-50 p-2 text-sm"><strong>{graph.active}</strong> · {byId[graph.active].label} {status[graph.active]&&`(${status[graph.active]})`}</p>}
  </div>;
}
