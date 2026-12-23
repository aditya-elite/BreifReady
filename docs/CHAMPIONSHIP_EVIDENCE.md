> Historical snapshot. See [current QA and demo](ROUND2_QA.md). Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# Championship engineering evidence
Generated from recorded JSON artifacts; not a live dashboard or independent validation.
## Screening comparison
| Dataset / revision | Correct | False confirmations | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| 200-case initial diagnostic | 189/200 | 11 | 87.9% | 100.0% | 93.6% |
| 200-case regression after fixes | 200/200 | 0 | 100.0% | 100.0% | 100.0% |
| 40-case regression previous release | 32/40 | 8 | 66.7% | 100.0% | 80.0% |
| 40-case regression current release | 40/40 | 0 | 100.0% | 100.0% | 100.0% |

The 200 cases use 20 correlated templates × 10 feature nouns; after failure inspection they are regressions. The 40 cases use five correlated templates × eight feature nouns. Neither is an independent human corpus. Raw candidates are scripted, not output from a competitor model.
## Ablation on 200 development regressions
| Stage | Accuracy | False confirmations |
|---|---:|---:|
| raw_confirmed_candidate | 40.0% | 120 |
| source_only | 45.0% | 110 |
| source_plus_lexical | 55.0% | 90 |
| source_plus_scope | 95.0% | 10 |
| complete_deterministic_candidate | 100.0% | 0 |

## Local end-to-end extraction
| Release | Successful requests | Exact title precision | Recall | Duplicate confirmations | Exact offset cases |
|---|---:|---:|---:|---:|---:|
| Previous | 30/30 | 100.0% | 91.3% | 1 | 30/30 |
| Current | 30/30 | 100.0% | 91.3% | 0 | 30/30 |

The local corpus is author-labelled after implementation. Exact-title confirmed-item metrics do not measure all classification, missing items or question quality.
## ASGI local load
| In-flight tasks | Successful / attempted | p50 ms | p95 ms | p99 ms | Requests/s | CPU seconds | Cumulative peak RSS KiB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 24/24 | 7.864 | 28.577 | 44.029 | 72.38 | 0.331 | 43144 |
| 4 | 24/24 | 7.805 | 36.026 | 42.11 | 66.91 | 0.359 | 43144 |
| 8 | 24/24 | 8.782 | 29.815 | 31.815 | 72.49 | 0.331 | 43144 |
| 16 | 24/24 | 7.641 | 22.551 | 24.137 | 85.42 | 0.281 | 43144 |

One process, no TCP, no real UI/model latency; in-flight tasks need not execute simultaneously. Small sample; not a capacity SLA.
## Scripted-provider pipeline
26 cases; 90.3% requirement precision, 94.2% recall, 90.8% classification accuracy; 0 pipeline errors. Gold-derived scripted proposals, not real LLM extraction.
## Test artifacts
- [championship-backend-tests.txt](championship-backend-tests.txt)
- [championship-frontend-tests.txt](championship-frontend-tests.txt)
- [championship-dom-smoke.txt](championship-dom-smoke.txt)
- [championship-browser.txt](championship-browser.txt)
- [championship-npm-ci.txt](championship-npm-ci.txt)

No live provider/NLI, independent annotations, user trials, production Vite build, full Vitest run or real-browser pass is claimed.
