// Compare immutable analysis snapshots; R IDs are local to a single analysis.
const key = r => r.title.trim().toLowerCase().replace(/\s+/g, " ");
const signature = r => JSON.stringify([r.status, r.description, r.is_contradiction,r.semantic_support,r.verification_status,
  (r.evidence || []).filter(e => e.backend?.verified).map(e => e.backend.matched_text || e.quote).sort()]);
export function compareAnalyses(previous, current) {
  if (!previous) return null;
  const before = previous.requirements, after = current.requirements;
  const changes = [];
  const used = new Set();
  for (const r of before) {
    const matches = after.filter(x => key(x) === key(r));
    if (matches.length === 1 && before.filter(x=>key(x)===key(r)).length===1) {
      const next = matches[0]; used.add(next.id);
      if (signature(r)!==signature(next)) changes.push({ kind:"modified", before:r, after:next });
    } else changes.push({kind:"removed_or_unmatched", before:r, after:null});
  }
  for (const r of after) if (!used.has(r.id)) changes.push({kind:"added_or_unmatched", before:null, after:r});
  const affected = (report, roots) => {
    const ids=new Set(roots);
    for (;;) {
      const prior=ids.size;
      for (const e of report?.edges || []) if (["depends_on","implements","clarifies"].includes(e.relation) && ids.has(e.target)) ids.add(e.source);
      if(ids.size===prior) break;
    }
    return (report?.nodes||[]).filter(n=>ids.has(n.id) && !roots.includes(n.id));
  };
  // Requirement IDs may be reassigned by the extraction model. Compare linked titles rather
  // than local IDs and include changes outside the requirement list.
  const linked=(response,field)=> {
    const names=Object.fromEntries(response.requirements.map(r=>[r.id,key(r)]));
    return (response[field]||[]).map(x=>JSON.stringify(field==="deliverables"?[x.item,x.tag,names[x.requirement_id]||null]:[x.text,x.priority,(x.requirement_ids||[]).map(id=>names[id]||id).sort()])).sort();
  };
  // Compare requirement-linked quantitative, graph and acceptance data without treating
  // position offsets or locally allocated IDs as persistent identities.
  const structure=(r,field)=>{
    const name=Object.fromEntries(r.requirements.map(q=>[q.id,key(q)]));
    const info=r.intelligence||{};
    if(field==="constraints")return (info.constraints||[]).map(c=>JSON.stringify([name[c.requirement_id]||c.requirement_id,c.metric,c.comparator,c.canonical_value,c.canonical_unit,c.actors,c.phase])).sort();
    if(field==="dependencies")return (info.edges||[]).filter(e=>e.relation==="depends_on").map(e=>JSON.stringify([name[e.source]||e.source,name[e.target]||e.target,e.inferred,e.rationale])).sort();
    if(field==="acceptance")return (info.requirements||[]).filter(q=>q.acceptance_proposal).map(q=>JSON.stringify([name[q.requirement_id]||q.requirement_id,q.acceptance_proposal.replace(/\bR[1-9]\d*\b/g,id=>name[id]||id)])).sort();
    if(field==="project type")return [r.project_type||""];
    if(field==="analysis mode")return [r.analysis_mode||"provider"];
    return linked(r,field);
  };
  const sectionChanges=[],sectionDeltas={};
  for(const field of ["deliverables","questions","constraints","dependencies","acceptance","project type","analysis mode"]){
    const b=structure(previous,field),a=structure(current,field);
    if(JSON.stringify(b)!==JSON.stringify(a)){
      sectionChanges.push(field);
      sectionDeltas[field]={removed:b.filter(x=>!a.includes(x)),added:a.filter(x=>!b.includes(x))};
    }
  }
  const requiresReview=changes.length>0||sectionChanges.length>0;
  return {changes, sectionChanges, sectionDeltas, requiresReview, previousImpacts:affected(previous.intelligence, changes.flatMap(c=>c.before?[c.before.id]:[])), currentImpacts:affected(current.intelligence, changes.flatMap(c=>c.after?[c.after.id]:[]))};
}
