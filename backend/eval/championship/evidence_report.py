"""Generate Markdown evidence from existing measured artifacts, no metric literals."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
E=ROOT/"backend/eval/championship"
D=ROOT/"docs"
def read(path):return json.loads(path.read_text())
def final(path):return list(read(path)["stages"].values())[-1]["metrics"]
def pct(x):return f"{100*x:.1f}%"
rows=[]
for label,p in [("200-case initial diagnostic",E/"pre_fix_200.json"),("200-case regression after fixes",E/"results.json"),("40-case fresh previous release",E/"fresh/baseline.json"),("40-case fresh current release",E/"fresh/results.json")]:
 m=final(p);rows.append(f"| {label} | {m['tp']+m['tn']}/{m['tp']+m['tn']+m['fp']+m['fn']} | {m['fp']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |")
s=["# Championship engineering evidence","Generated from recorded JSON artifacts; not a live dashboard or independent validation.","## Screening comparison","| Dataset / revision | Correct | False confirmations | Precision | Recall | F1 |","|---|---:|---:|---:|---:|---:|",*rows,"","The 200 cases use 20 correlated templates × 10 feature nouns; after failure inspection they are regressions. The 40 cases use five correlated templates × eight feature nouns. Neither is an independent human corpus. Raw candidates are scripted, not output from a competitor model.","## Ablation on 200 development regressions","| Stage | Accuracy | False confirmations |","|---|---:|---:|"]
for name,val in read(E/"results.json")["stages"].items():
 m=val["metrics"];s.append(f"| {name} | {pct(m['accuracy'])} | {m['fp']} |")
s+=["","## Local end-to-end extraction","| Release | Successful requests | Exact title precision | Recall | Duplicate confirmations | Exact offset cases |","|---|---:|---:|---:|---:|---:|"]
for label,path in [("Previous",E/"local_baseline.json"),("Current",E/"local_results.json")]:
 d=read(path);s.append(f"| {label} | {d['successful_requests']}/{d['cases']} | {pct(d['precision'])} | {pct(d['recall'])} | {d['duplicate_confirmations']} | {d['exact_offset_cases']}/{d['cases']} |")
s+=["","The local corpus is author-labelled after implementation. Exact-title confirmed-item metrics do not measure all classification, missing items or question quality.","## ASGI local load","| In-flight tasks | Successful / attempted | p50 ms | p95 ms | p99 ms | Requests/s | CPU seconds | Cumulative peak RSS KiB |","|---:|---:|---:|---:|---:|---:|---:|---:|"]
for r in read(E/"load_results.json")["stages"]:
 s.append(f"| {r['concurrency']} | {r['success']}/{r['requests']} | {r['p50_ms']} | {r['p95_ms']} | {r['p99_ms']} | {r['requests_per_second']} | {r['process_cpu_seconds']} | {r['process_peak_rss_kib']} |")
d=read(ROOT/"backend/eval/last_run_scripted_v2.json")
s+=["","One process, no TCP, no real UI/model latency; in-flight tasks need not execute simultaneously. Small sample; not a capacity SLA.","## Scripted-provider pipeline",f"{d['cases']} cases; {d['requirement_precision_pct']}% requirement precision, {d['requirement_recall_pct']}% recall, {d['classification_accuracy_pct']}% classification accuracy; {d['pipeline_errors']} pipeline errors. Gold-derived scripted proposals, not real LLM extraction.","## Test artifacts"]
for file in ["championship-backend-tests.txt","championship-frontend-tests.txt","championship-dom-smoke.txt","championship-browser.txt","championship-npm-ci.txt"]:
 s.append(f"- [{file}]({file})")
s+=["","No live provider/NLI, independent annotations, user trials, production Vite build, full Vitest run or real-browser pass is claimed.",""]
(D/"CHAMPIONSHIP_EVIDENCE.md").write_text("\n".join(s))
