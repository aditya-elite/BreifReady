/** Immutable projections: evidence uses only server-verified quotations. */
export function traceRows(response) {
  const info=response.intelligence;
  return response.requirements.map(r=>{
    const insight=info?.requirements?.find(i=>i.requirement_id===r.id);
    return {id:r.id,analysisMode:response.analysis_mode||"provider",title:r.title,status:r.status,verification:r.verification_status||"not_available",
      evidence:(r.evidence||[]).filter(e=>e.backend?.verified).map(e=>({quote:e.backend.matched_text||e.quote,start:e.backend.start,end:e.backend.end})),
      checks:r.verification_checks||[],
      dependencies:(info?.edges||[]).filter(e=>e.relation==="depends_on"&&e.source===r.id).map(e=>({id:e.target,inferred:e.inferred})),
      deliverables:response.deliverables.filter(d=>d.requirement_id===r.id).map(d=>({id:d.id,item:d.item,tag:d.tag})),
      questions:response.questions.filter(q=>q.requirement_ids.includes(r.id)).map(q=>({id:q.id,text:q.text,priority:q.priority})),
      acceptance:insight?.acceptance_proposal||null, acceptanceStatus:insight?.acceptance_proposal?"proposed_not_approved":"not_available",
      review:r.is_contradiction?"conflict":r.status!=="CONFIRMED"?"open":"human_review_required"
    };
  });
}
export function readinessReport(response,reviewed=true) {
  const rows=traceRows(response);
  const conflicts=rows.filter(r=>r.review==="conflict").map(r=>r.id);
  const open=rows.filter(r=>r.status!=="CONFIRMED").map(r=>r.id);
  const high=response.questions.filter(q=>q.priority==="HIGH").map(q=>q.id);
  const unresolvedDependencies=rows.flatMap(r=>r.status==="CONFIRMED"?r.dependencies.filter(d=>rows.some(t=>t.id===d.id&&t.status!=="CONFIRMED")).map(d=>({from:r.id,to:d.id,inferred:d.inferred})):[]);
  const missingAcceptance=rows.filter(r=>r.status==="CONFIRMED"&&!r.acceptance).map(r=>r.id);
  const reasons=[];
  if(!reviewed) reasons.push("Candidate revision has not been accepted.");
  if(conflicts.length)reasons.push("Contradictory requirements: "+conflicts.join(", "));
  if(high.length)reasons.push("High-priority questions: "+high.join(", "));
  if(unresolvedDependencies.length)reasons.push("Potential unresolved prerequisite links: "+unresolvedDependencies.map(d=>d.from+" → "+d.to).join(", "));
  if(open.length)reasons.push("Open scope items: "+open.join(", "));
  if(missingAcceptance.length)reasons.push("No proposed acceptance step: "+missingAcceptance.join(", "));
  const status=!rows.length?"No requirements":!reviewed?"Blocked: pending revision review":conflicts.length?"Blocked: contradictions":high.length?"Blocked: high-priority decisions":unresolvedDependencies.length?"Review potential dependencies":open.length||missingAcceptance.length?"Requires clarification":"Ready for human review; not client approval";
  return {status,reasons,confirmed:rows.filter(r=>r.status==="CONFIRMED").length,open,conflicts,high,unresolvedDependencies,missingAcceptance};
}
// CSV cells are neutralized for spreadsheet formula execution and quoted for commas/newlines.
const cell=(value)=>{let v=String(value??"");if(/^[\s]*[=+\-@\t\r\n]/.test(v))v="'"+v;return '"'+v.replaceAll('"','""')+'"';};
export function traceCsv(rows) {
  const header=["ID","Analysis mode","Requirement","Status","Verification","Evidence (UTF-16 offsets)","Dependencies","Deliverables","Questions","Acceptance proposal","Acceptance status","Review status","Verification checks"];
  const lines=rows.map(r=>[r.id,r.analysisMode,r.title,r.status,r.verification,r.evidence.map(e=>`${e.quote} [${e.start},${e.end})`).join(" | "),r.dependencies.map(d=>d.id+(d.inferred?" (inferred)":"")).join("; "),r.deliverables.map(d=>d.id+" "+d.item+" ("+d.tag+")").join("; "),r.questions.map(q=>q.id+" "+q.text).join("; "),r.acceptance,r.acceptanceStatus,r.review,r.checks.map(c=>c.check+": "+c.result+" ("+c.reason+")").join("; ")]);
  return [header,...lines].map(r=>r.map(cell).join(",")).join("\r\n");
}
export function reviewItems(comparison){
  if(!comparison)return [];
  return [...comparison.changes.map((c,i)=>({id:"requirement-"+i,label:(c.before?.title||"New")+" → "+(c.after?.title||"Removed/unmatched"),kind:c.kind})),
  ...(comparison.sectionChanges||[]).map((s,i)=>({id:"section-"+i,label:s,kind:"section_changed"}))];
}
export function reviewGate(comparison,decisions){
  const items=reviewItems(comparison);
  const pending=items.filter(i=>!["accept","reject"].includes(decisions[i.id])).length;
  const rejected=items.filter(i=>decisions[i.id]==="reject").length;
  return {pending,rejected,canAccept:items.length>0&&pending===0&&rejected===0};
}
