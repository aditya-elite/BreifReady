"""Evaluate an explicitly supplied, already-downloaded local NLI model without network access."""
import argparse,json,time,statistics,tracemalloc
from pathlib import Path
from app.services.nli import load_model
from app.services.verifier import verify_requirements
from app.schemas.llm_output import LLMRequirement
from eval.excellence.run_ablation import metrics

def main():
    p=argparse.ArgumentParser();p.add_argument("--model-dir",required=True);p.add_argument("--max-cases",type=int,default=45);a=p.parse_args()
    if not Path(a.model_dir).is_dir():p.error("An existing local safetensors model directory is required; no download is performed.")
    t=time.perf_counter();tracemalloc.start();nli=load_model(a.model_dir);loading_ms=(time.perf_counter()-t)*1000
    cases=json.loads(Path(__file__).with_name("heldout.json").read_text())[:max(1,min(a.max_cases,45))]
    rows=[];count=0
    for c in cases:
        start=time.perf_counter()
        r=verify_requirements(c["source"],[LLMRequirement(id="R1",title=c["claim"],status="CONFIRMED",evidence=[{"quote":c["quote"]}])])[0]
        decision="not_run_deterministic_rejection"
        if r.status=="CONFIRMED":
            decision=nli(c["quote"],c["claim"]);count+=1
        rows.append(dict(id=c["id"],actual=decision=="entailment",expected=c["expected"],decision=decision,ms=(time.perf_counter()-start)*1000))
    _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    print(json.dumps({"mode":"actual local NLI screening; candidate-level synthetic labels; not live extraction","loading_ms":loading_ms,"python_allocations_peak_bytes":peak,"nli_calls":count,"metrics":metrics(rows),"rows":rows},indent=2))
if __name__=="__main__":main()
