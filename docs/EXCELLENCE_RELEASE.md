> Historical snapshot. See [current QA and demo](ROUND2_QA.md). Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# BriefReady excellence release: local-only
This is the next source revision after Final Local Upgrade. It has not been deployed. No paid API calls, live LLM requests, model download, or participant research were performed.

## Engineering changes
* Requirement-level verification trace records actual source evidence, scope/constraint rule, and lexical heuristic checks, including partial, failed and skipped checks. Optional local NLI adds per-candidate result when it actually runs; absent inference is not presented as passed. NLI model loading and inference are serialized; this is not a guaranteed process-level timeout or memory limit.
* Server and client validate that confirmed scope is the exact ordered projection of confirmed requirement titles, rather than merely the same item count. This rejects same-length substituted content. The updated schema test fixture uses correct titles; a new adversarial schema test verifies rejection.
* Searchable, filterable traceability matrix derives evidence with UTF-16 offsets, actual verification checks, dependencies, linked deliverables, questions, proposed acceptance criteria and open review status from the checked response. CSV neutralizes leading spreadsheet formula characters and preserves quotes. The example CSV is explicitly scripted.
* Readiness explains conflicts, unanswered high-priority questions, potential inferred dependencies, missing acceptance proposals and pending review. Inferred links do not become contractual blockers.
* Per-change accept/reject decisions are recorded in the bounded session revision ledger. All changes, including changed questions, deliverables and project type, must be accepted before applying the candidate for draft export. With mixed decisions the user restores the baseline and clarifies/reanalyses; no unsafe automatic merge of evidence across analyses. This is draft acknowledgement, not client approval. JSON export includes traceability and readiness. No persistent approval database.
* Cycle detection on dependency edges marks potentially cyclic inferred links for review. Existing architecture, graph, clarification, source evidence, acceptance, exports and optional adapter retained.

## Verified checks
| Check | Result |
|---|---:|
| Baseline backend tests | 359 passed |
| Updated backend tests | 361 passed |
| Baseline isolated frontend tests | 11 passed |
| Updated isolated frontend tests | 16 passed |
| Existing synthetic development diagnostics | 105/105 |
| Existing scripted backend pipeline | 26/26 completed, 90.3% precision, 94.2% recall, 90.8% classification, 0% false-confirmed on that dataset |
| DOM integration | 8 workflow assertions passed |
| Frozen new synthetic candidate screening | 42/45 |

DOM workflow test actually renders the application in jsdom using the copied original React dependencies and a diagnostic Babel JSX transform. A test-only fetch adapter invokes the real FastAPI ASGI route using TestClient and a scripted provider. The test covers labelled cached sample, traceability, search, graph, analysis response, clarification gate, per-change decisions and structured export. It does not exercise network transport, actual browser layout, clipboard implementation, Vite production build, or actual LLM. The clipboard is stubbed. A full browser smoke was attempted; Chromium wrapper exists but its executable is missing. The offline npm install fails on uncached dependencies; using original Windows packages directly fails because Linux Rollup binary is absent. All failures retained in docs. A normal npm ci on the user's machine and actual local Playwright run remain required.

## Frozen synthetic diagnostic and ablation
45 new developer-authored candidate-screening cases were labelled before modifications; SHA-256 digest stored in eval/excellence/heldout.sha256. Predictor changes were not tuned against the results. The 105 earlier diagnostics are development/regression data; the original 26 pipeline cases are separate scripted extraction data. Total 150 candidate/conflict diagnostic cases (45 frozen + 105 previous; not independent human annotation). The full raw held-out data and result details are included.
The comparison here intentionally assumes every scripted raw candidate is proposed confirmed; this is NOT a claim about a conventional general-purpose LLM.
| Screening approach | TP | FP | TN | FN | Accuracy | Precision | Recall | F1 | False confirmations / accepted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw scripted proposals | 19 | 26 | 0 | 0 | 42.22% | 42.22% | 100% | 59.38% | 57.78% |
| Source only | 19 | 25 | 1 | 0 | 44.44% | 43.18% | 100% | 60.32% | 56.82% |
| Source + lexical/entity heuristic (includes normalized lexical tokens) | 19 | 12 | 14 | 0 | 73.33% | 61.29% | 100% | 76.00% | 38.71% |
| Source + bounded scope/constraint guard | 19 | 9 | 17 | 0 | 80.00% | 67.86% | 100% | 80.85% | 32.14% |
| Complete deterministic candidate screening | 19 | 3 | 23 | 0 | 93.33% | 86.36% | 100% | 92.68% | 13.64% |

Previous revision scored the same 42/45 on this frozen set. New verification traceability and UI improvements do not imply newly improved model accuracy. Three false confirmations remain in the frozen final results. Genuine multilingual robustness and semantic entailment remain incomplete. Timings and Python allocation peaks are in ablation_results.json; instrumented candidate-only measurements, not end-to-end LLM latency, and not total process memory. No live competitor comparison was conducted.
Reproduce with backend working directory: python -m eval.excellence.run_ablation. Compare prior same source (set PYTHONPATH to prior backend) using python eval/excellence/run_ablation.py --previous. Do not alter heldout.json. If tuning against the exposed failures later, create a new frozen set.

## NLI options and limitations
Candidate model cards reviewed:
* cross-encoder/nli-deberta-v3-small: https://huggingface.co/cross-encoder/nli-deberta-v3-small (Apache-2.0, English NLI, small architecture candidate)
* MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli: https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli (MIT, English, base architecture candidate)
No weights, torch, transformers or ONNX runtime available here. Neither model was downloaded or executed. Accuracy, actual size, CPU latency, multilingual effectiveness and memory usage on the target device remain unmeasured; model card labels/licenses are not performance guarantees. With authorized local installation, supply existing compatible safetensors model directory and explicit entailment/contradiction/neutral labels. Run python -m eval.excellence.nli_benchmark --model-dir /path/to/model. Adapter never promotes deterministic rejections. Avoid enabling untested models in the competition demo. NLI benchmark measures Python allocations, not native memory. No Z3 dependency introduced; existing Decimal interval reasoning remains bounded, not a general constraint solver.

## Local run and reproducibility
Follow README. Backend install requirements and requirements-dev in your own virtual environment. Run python -m pytest, python -m eval.run_eval, python -m eval.excellence.run_ablation. Frontend npm ci, npm run build, npm run test, npm run test:provenance, npm run dev. Optional diagnostic DOM harness: from frontend run node qa/diagnostic-build.cjs then node qa/dom-smoke.cjs. Set BRIEFREADY_TEST_PYTHON to the backend venv interpreter if needed. It requires the installed npm modules and backend Python deps. For actual browser smoke: install Python Playwright and a compatible Chromium locally, then python qa/browser-smoke.py; optionally set PLAYWRIGHT_CHROMIUM_EXECUTABLE. This launches loopback-only test servers with a scripted provider, not deployment. The qa/web generated diagnostic output is intentionally excluded from archive. Standard browser test with Vite and real API still required.
The optional live benchmark command already exists (python -m eval.run_eval --live). Do not use until provider authorization and budget are supplied. See VALIDATION_PROTOCOL.md for general-purpose baseline, timed study, and judge demo.

## Official rubric (provisional estimate)
| Criterion | Max | Previous estimate | New estimate | Remaining gap |
|---|---:|---:|---:|---|
| Core workflow end to end | 30 | 26 | 27 | DOM/ASGI scripted path verified, live provider and actual browser missing |
| Technical depth and reliability | 25 | 23 | 23 | Three new frozen-label false confirmations; NLI untested |
| Progress against plan | 20 | 18 | 18 | Original interviews and live benchmark not done |
| Three named improvements | 15 | 14 | 14 | Based on original proposal's three differentiators; organizer may mean separate named improvements |
| Usability so far | 10 | 7 | 8 | DOM workflow, not real-browser mobile/accessibility or real-user evidence |
| Total | 100 | 88 | 90 | Estimate only |
No deployment deduction applied per user request; the official Round 2 plan explicitly mentions a deployed MVP, so an actual judge may score differently. No 95+ guarantee.
