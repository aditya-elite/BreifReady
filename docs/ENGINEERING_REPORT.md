> Historical snapshot. See [current QA and demo](ROUND2_QA.md). Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# BriefReady — Round 2 reliability upgrade

## Scope
A new, sanitized source distribution, with no deployment or external LLM calls performed. Original archive remains unchanged. Existing API contract and React/FastAPI stack preserved.

## Architecture
Browser input and client clarification history → FastAPI /analyze → LLM schema validation (one bounded retry) → evidence matching with original UTF-16 offset mapping → conservative scope guards and semantic concept coverage → ambiguity, contradiction, checklist reconciliation → deterministic brief and deliverables → provenance-aware React draft and export.

No new database or compulsory external model. The conservative verifier is NOT an NLI model or proof of entailment. It prioritizes reducing unsafe confirmations at the cost of increased human review.

## Feature traceability
| Plan | Current implementation |
|---|---|
| F1 input | existing InputForm and request validation |
| F2 extraction | existing provider adapters, updated prompts |
| F3 classification | scope_safety.py, semantics.py, verifier.py |
| F4 evidence | verifier.py, RequestHighlighter.jsx |
| F5 ambiguity | ambiguity.py, title-vague demotion, pipeline enrichment |
| F6 missing | checklists.py, negation-aware triggered decisions |
| F7 schema | existing schemas and safe validation-error summaries |
| F8 brief | brief_builder.py, evidence-preserving draft |
| F9 checklist | brief_builder.py, Checklist.jsx, independent deliverable check |
| F10 questions | existing ranked questions, ClarificationPanel.jsx |
| F11 edit/copy | draft.js, BriefEditor.jsx, format.js, JSON export |
| F12 sample/error | existing sample/error UI, regenerated sample, revised timeout |
| Beyond initial plan | readiness gate, clarification entry and source history, search/filter |

## Testing performed
- Backend: 306 tests passed (including 21 new safety tests), 1 Starlette deprecation warning. Ran the archived pure-Python pytest dependencies outside the deliverable because package downloads were unavailable. The regex package's Linux extension was unavailable; the conservative fallback was exercised. Production install should use the declared regex dependency and rerun all tests.
- Frontend provenance: 5 Node-native tests passed, including edited scope, edited deliverables and evidence export.
- Frontend syntax: 33 JS/JSX/MJS modules parsed with the archived Babel parser.
- Frontend original Vitest suite and production build/browser interaction were NOT rerun because the bundled Rollup/esbuild artifacts target Windows and dependency downloads/cache were unavailable. Install dependencies locally and run them before judging.
- Backend API tests exercise the actual FastAPI endpoint using explicitly injected fake providers. They do not validate availability, cost, latency or quality of an actual external LLM.
- Existing scripted dataset: 26/26 pipeline successes. Gold-derived fake LLM responses deliberately contain defects, and the test does not measure actual LLM accuracy.
- No real client data, no live API requests, no deployment and no spending.

## Re-scored benchmark: same deterministic 26-case dataset
The original implementation was rerun with the new strict label scorer and the same missing-regex fallback; no other safety fixes applied to baseline. Exact titles/explicit aliases are a conservative metric, not human equivalence. Failed cases count against recall. Matched-but-misclassified confirmed items now count as false confirmations.

| Metric | Original | Upgrade |
|---|---:|---:|
| Pipeline success | 100% | 100% |
| Requirement precision (strict labels) | 91.5% | 90.3% |
| Requirement recall (strict labels) | 94.2% | 94.2% |
| Classification accuracy on matches | 98.5% | 90.8% |
| False confirmations | 2.0% | 0.0% |
| Contradiction detections | 3/3 | 3/3 |

The upgrade is more cautious: it trades some classification accuracy and precision for fewer false commitments on this dataset. These are development fixtures, not independent held-out corpus results. The previous submitted live result remains historical and NOT directly comparable. The current scripted v2 JSON includes latency of the fake model pipeline only, not real AI processing. Raw-extraction comparison is a comparison before/after deterministic processing, not a separate chatbot baseline. Do not claim that model accuracy improved.

## Safety review
- Original submitted ZIP contained a backend .env with a nonplaceholder credential; it is excluded here. Rotate that key at the provider. This archive contains only placeholders.
- Schema size limits, request body cap, server-side credentials, CORS, per-IP rate limiting, bounded retry and text-safe exception handling retained.
- Provider calls send client text to an external service. Review provider retention and redact sensitive data before using.
- Prompt delimiters reduce risk but are not an injection-proof isolation boundary; inspect results. Output is rendered as React text.
- Scope guard recognizes likely negation, optionality, conditions, numerical bounds and vague title phrases. Context matching may conservatively demote unrelated items; multilingual entailment and scope parsing are not fully solved.
- Exact budget and ISO-date contradiction rules added. More complex, phase-scoped and superseding statements still require human judgement.
- Excluded and conditional statements are flagged as uncertain in the existing three-status contract, not converted to verified positive scope. There is no separate verified exclusion schema.
- Confirmation of deliverables requires independent heuristic support from linked evidence.
- Manual scope changes are proposals and edited deliverables are suggested. Original verification is not changed.
- Clarification history is session-only. Real client statements are supplied by the human; combined sources are reanalysed through existing provider. Automatic conflict resolution is not guaranteed.
- Readiness is a transparent rule-based gate, not a predicted project success score.
- The key was not used/revoked, and the received source archive was not altered.

## Estimated rubric, conditional on a local live demo
Core workflow 25/30; depth/reliability 21/25; progress 17/20; three differentiators proxy 13/15; usability 8/10: 84/100 estimated. This is a judgement, not official marks; the three improvements are assumed to be the Round 1 differentiators. Deployment and live/browser checks remain unverified. No 95+ score is claimed.

## Remaining work and local release gate
1. Rotate credential; create a fresh backend .env using .env.example, select a configured provider.
2. Install actual Python and frontend dependencies; run pytest and npm test / npm run build.
3. Run a local live unseen request, a denial/conditional example, a clarification cycle and export; verify every confirmed requirement.
4. Run a held-out live benchmark with independent human adjudication and an equivalent general-purpose LLM baseline (requires permission to use credits).
5. Capture user interviews, latency and usability measurements without fabricating evidence.
6. Verify API keys never appear in frontend build or shareable package.
7. Deployment remains intentionally deferred; follow existing README when ready.
