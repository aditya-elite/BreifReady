/** A deterministic, bounded graph neighborhood. Every displayed edge joins visible nodes. */
export function graphNeighborhood(report, selected=null, search="", max=18) {
  const nodes=report?.nodes||[], edges=report?.edges||[];
  const needle=search.trim().toLowerCase();
  const matches=nodes.filter(n=>!needle || (n.id+" "+n.label).toLowerCase().includes(needle));
  const active=selected && nodes.some(n=>n.id===selected) ? selected : matches.find(n=>n.kind==="requirement")?.id || matches[0]?.id;
  const connected=new Set(active?[active]:[]);
  for(const e of edges) {
    if(e.source===active) connected.add(e.target);
    if(e.target===active) connected.add(e.source);
  }
  const chosen=nodes.filter(n=>connected.has(n.id) && (!needle || n.id===active || matches.some(m=>m.id===n.id))).slice(0,max);
  const ids=new Set(chosen.map(n=>n.id));
  return {active,nodes:chosen,edges:edges.filter(e=>ids.has(e.source)&&ids.has(e.target)),matches,omitted:connected.size-chosen.length};
}


// Cycles in inferred links are review signals, not verified blockers.
export function dependencyCycles(report){
  const adjacency=new Map();
  for(const e of report?.edges||[])if(e.relation==="depends_on"){if(!adjacency.has(e.source))adjacency.set(e.source,[]);adjacency.get(e.source).push(e.target);}
  const seen=new Set(),active=new Set(),path=[],cyclic=new Set();
  function visit(node){
    if(active.has(node)){for(const n of path.slice(path.indexOf(node)))cyclic.add(n);return;}
    if(seen.has(node))return;
    seen.add(node);active.add(node);path.push(node);
    for(const n of adjacency.get(node)||[])visit(n);
    path.pop();active.delete(node);
  }
  for(const n of adjacency.keys())visit(n);
  return [...cyclic].sort();
}
