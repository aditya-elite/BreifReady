"""Frozen synthetic candidate-screening diagnostic, no live LLM calls.

All candidates are scripted as CONFIRMED. The raw proposal is not a conventional LLM
baseline. Gold labels are authored by the implementing assistant, not human experts.
"""
import argparse,hashlib,json,time,statistics,tracemalloc
from pathlib import Path
from app.schemas.llm_output import LLMRequirement
from app.services.verifier import verify_requirements,locate
from app.services.semantics import check_semantic_support
from app.services.scope_safety import scope_risk

def metrics(rows):
    tp=sum(r['actual'] and r['expected'] for r in rows)
    fp=sum(r['actual'] and not r['expected'] for r in rows)
    tn=sum(not r['actual'] and not r['expected'] for r in rows)
    fn=sum(not r['actual'] and r['expected'] for r in rows)
    div=lambda a,b: round(a/b,4) if b else None
    times=sorted(r['ms'] for r in rows)
    return dict(tp=tp,fp=fp,tn=tn,fn=fn,accuracy=div(tp+tn,len(rows)),precision=div(tp,tp+fp),recall=div(tp,tp+fn),f1=div(2*tp,2*tp+fp+fn),false_confirmation_rate=div(fp,tp+fp),median_ms=round(statistics.median(times),4),p95_ms=round(times[max(0,__import__('math').ceil(.95*len(times))-1)],4))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--previous',action='store_true');args=ap.parse_args()
    path=Path(__file__).with_name('heldout.json')
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest==path.with_suffix('.sha256').read_text().strip(),"Frozen labels were changed"
    cases=json.loads(path.read_text())
    stages=["previous_full"] if args.previous else ["raw_confirmed_candidate","source_only","source_plus_lexical","source_plus_scope","complete_deterministic_candidate"]
    output={}
    for stage in stages:
        rows=[]
        tracemalloc.start()
        for c in cases:
            s,h,q=c['source'],c['claim'],c['quote']
            start=time.perf_counter()
            if stage=="raw_confirmed_candidate":actual=True
            elif stage=="source_only":actual=locate(s,q).exists
            elif stage=="source_plus_lexical":actual=locate(s,q).exists and check_semantic_support(h,None,[q],apply_scope=False).value=="supported"
            elif stage=="source_plus_scope":actual=locate(s,q).exists and not scope_risk(h,None,[q],s)
            else:
                r=verify_requirements(s,[LLMRequirement(id="R1",title=h,status="CONFIRMED",evidence=[{"quote":q}])])[0]
                actual=r.status=="CONFIRMED"
            rows.append(dict(id=c['id'],expected=c['expected'],actual=actual,ms=(time.perf_counter()-start)*1000))
        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        output[stage]={"metrics":metrics(rows),"python_allocations_peak_bytes":peak,"rows":rows}
    print(json.dumps({"mode":"frozen synthetic candidate screening; no live extraction or NLI; tracemalloc excludes process RSS/native allocations; timings include instrumentation","dataset_sha256":digest,"cases":len(cases),"stages":output},indent=2))
if __name__=="__main__":main()
