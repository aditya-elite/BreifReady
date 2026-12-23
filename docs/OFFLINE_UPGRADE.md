> Historical snapshot. See [current QA and demo](ROUND2_QA.md). Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# BriefReady: Offline Intelligence Upgrade

This release extends the Excellence Edition without deployment, paid API calls, or model downloads.

## Changes
- New explicit POST /analyze/local route and frontend mode. It uses a deterministic, English-first, extractive rules engine rather than a provider, on the same verification, contradiction, checklist and brief pipeline. It does not call a provider or claim NLI. Arbitrary user requests can be analysed without an API key.
- Provider mode stays separate; there is no silent fallback. Cached sample, local rules and provider output are identified separately. Clarifications retain mode. Exports identify the mode.
- Conservative screening for historical store context, selected foreign-language negative and optional markers, and explicit payment/platform alternatives. This is not general multilingual understanding.
- Change impact now includes structured constraints, inferred dependencies, acceptance criteria, project type and analysis mode, rather than just requirements and deliverables. Old/new section values and revision audit records support human review.
- New regression tests, pure JS mode tests, ASGI-backed DOM checks and frozen synthetic screening ablation.

## Reproduce locally
Use README local startup instructions. No LLM API key is required for the local rules button. On an ordinary development machine, install the dependencies and run the frontend and backend; enter:
```
Build a website. Add a contact form. Budget is INR 5000.
```
Click **Analyse locally (no API key)**, examine the local mode banner and verify the evidence. Add clarification `Budget is INR 6000.` and inspect the conflict and review gate before accepting the proposed revision. Export the review draft; mode and revision decisions remain identifiable. This is a human-review draft, not a contract.

## Verified results in this execution
| Check | Result |
|---|---|
| Backend pytest | 371 passed (one test-client deprecation warning) |
| Node pure JS suites | 20 passed |
| Transformed React/Tailwind + jsdom with real FastAPI ASGI | 11 DOM workflow assertions passed, including local request, mode-preserving export and local clarification |
| Developer synthetic safety regressions | 105/105 (60 + 30 + 15) |
| Prior frozen 45-case screening set, now a regression set used for tuning | 45/45, formerly 42/45 |
| New frozen 30-case candidate screening set, previous release | 22/30, 8 false confirmations |
| Same new frozen set, new release | 30/30, zero false confirmations |
| 26-case scripted-provider pipeline | 0 pipeline errors, 90.3% requirement precision, 94.2% recall, 90.8% classification accuracy, 0% false-confirmed rate |

The new 30-case set was authored and hash-frozen before changes and not tuned after evaluation. It is synthetic and author-labelled, intentionally probes scope safety, and is not an independently annotated or representative dataset. Candidate-level metrics are not extraction accuracy. Previous 45 cases are now development regressions, not held-out evidence. Scripted extraction is derived from gold items with injected defects; these results do not establish real-provider or local extractor accuracy.

Raw artifacts: `backend/eval/offline_upgrade/`, `docs/offline-backend-tests.txt`, `docs/offline-frontend-tests.txt`, `docs/offline-dom-smoke.txt`, `docs/offline-diagnostic-build.txt`, `docs/offline-scripted-eval.txt`.

## Remaining limitations
- The local rules recognizer is deliberately bounded and conservative; it can omit implicit or unsupported clauses, and is not an equivalent replacement for an LLM. Unprocessed clauses are signalled; users should review the entire source.
- No live LLM, NLI model, load-testing claim, real-user study or deployment verification. No API credits used.
- This environment lacked offline npm native dependencies and Chromium. The previous Vite/Vitest and real-browser failures remain unresolved; the Babel/Tailwind diagnostic and jsdom/ASGI workflow are not substitutes for a production build or browser test. Run npm ci, npm run build, npm test and real-browser workflow checks on a normal development machine.
- Some historical docs describe earlier versions; this report and current source take precedence. Nothing here establishes a guaranteed competition score.
