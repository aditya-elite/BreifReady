> Historical snapshot. See [current QA and demo](ROUND2_QA.md). Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# BriefReady Championship Edition — local release

## Scope and actual changes

Base: Offline Intelligence Upgrade. Preserves the existing React/FastAPI application and provider/local/sample workflows. No deployment, paid API, model download or external provider activity.
- Past-tense existing-system facts now require review; retention explicitly requested remains eligible for confirmation.
- Distinct conjuncts sharing one synonym cluster no longer silently count as supported. Conservative rule can demote some legitimate paraphrases.
- Provider-free mode deduplicates exact repeated clauses and records skipped source clauses with exact UTF-16 offsets and reasons. UI provides a review list; JSON export includes it. Frontend rejects mismatched source spans. This is an aid to review, not comprehensive coverage.
- Fixed rate limiter tracking capacity: at saturation new peers fail closed without evicting live buckets; pruning recovers expired capacity. Existing per-process/NAT limitation remains.
- Removed arbitrary field names from validation messages and unmatched routes from access logs. Invalid negative Content-Length rejected. API responses add no-store, nosniff, no-referrer. Reverse proxies and server logs require separate configuration; no claim of full security audit.
- Export waits for pending analysis. Updated sample response schema; generated sample remains labelled.
- Added tests and reproducible synthetic evaluation, comparative ablation, actual local ASGI load and generated evidence report.

## Architecture
React input → explicit provider or local endpoint → FastAPI body cap / validation / rate limit → structured model output or extractive rules → verifier (quote span, lexical checks, scope guards, optional local NLI for provider mode) → ambiguity/conflicts/checklists → deterministic brief + traced deliverables/questions → React source view and revision review → editable draft/export. Stateless backend, revision data in browser memory, no new accounts or database. Local omission metadata discriminates unprocessed text, not confirmed scope. See API_SCHEMA.json for the machine-readable endpoint contract.

## Proposal traceability
Original Round 1 proposal pp. 2, 8–10, 19–20, inspected in this execution. Mandatory F1–F12 below. Evidence links refer to source and tests in this release, not public deployment. The proposal names three **differentiators** (p. 2); no distinct list of three Round 2 promised improvements was found, so these are proxies, not invented commitments.

| ID | Commitment | Implementation evidence | Validation |
|---|---|---|---|
| F1 | Input and validation | InputForm.jsx; schemas/request.py; middleware.py | test_api, test_championship |
| F2 | Extraction | pipeline.py; local_analysis.py; llm adapters | scripted fixtures, 30 local requests; live extraction unverified |
| F3 | C/U/M classification | verifier.py, checklists.py, response.py | backend regression / scripted benchmark |
| F4 | Evidence match/highlight | verifier.py; RequestHighlighter.jsx | backend Unicode/offset tests; real browser pending |
| F5 | Vague-term detection | ambiguity.py, scope_safety.py | test_pipeline, test_round2, safety suites |
| F6 | Missing decision detection | checklists.py | test_pipeline, scripted evaluation |
| F7 | Schema validation | llm_output.py, response.py | test_schemas, test_api |
| F8 | Deterministic brief | brief_builder.py, draft.js | test_brief_builder, DOM review/export |
| F9 | Deliverables | pipeline.py; Checklist.jsx | test_pipeline, scripted sample |
| F10 | Prioritized questions | pipeline.py; QuestionList.jsx | test_pipeline, scripted evaluation |
| F11 | Inline editing and copy | BriefEditor.jsx, draft.js, format.js | pure JS tests and DOM copy |
| F12 | Sample/loading/errors | App.jsx, ErrorBanner.jsx | DOM sample and ASGI; complete browser/Vitest not verified |

Original proposal also planned interviews, independent team labels, timed manual vs product review, user satisfaction, question quality and deployed MVP. These are NOT completed here. Public deployment intentionally deferred at user's request. Original three differentiation principles:
1. Evidence-backed extraction: 200-case developer screening diagnostic 189/200 → 200/200 after repairs; now regression. Templated 40-case regression: 32/40 → 40/40. Real LLM extraction remains unverified.
2. Context-aware ambiguity: explicit historical facts, phase, optionality, multilingual marker, actor and scope checks; local skips now visible. 105 prior developer safety regressions rerun.
3. Controlled brief generation: deterministic CONFIRMED projection, human edits marked proposals, review gate and traceable export. Tests demonstrate that fixture-driven and local results cannot silently be promoted by edits.

## Evidence and score
See CHAMPIONSHIP_EVIDENCE.md (generated from actual artifacts) and raw backend/eval/championship. Candidate screening's 100% after tuning does not mean real-world extraction accuracy. The 30-case local exact-title test still misses four items; the 26-case scripted-provider benchmark does not attain suggested 95% precision/recall/classification targets.

Provisional rubric estimate (not official): 29/30 core (local verified, provider scripted); 24/25 technical depth (new screening, bounded resources, load checks; no independent/live benchmark); 18/20 progress (F1–F12 implementation, original interview/deployment commitments outstanding); 14/15 three improvements (proposal differentiators as proxy; actual named improvements not supplied); 8/10 usability (DOM checks, real browser/user trial blocked). **93/100** conditional on judges accepting this evidence. No marks guaranteed. Do not present 98/100 as demonstrated.

## Reproduction
On a normal development machine install backend and frontend dependencies using README. From backend:
- python -m pytest
- python -m eval.championship.run_ablation
- python -m eval.championship.fresh.run_ablation
- python -m eval.championship.local_benchmark
- python -m eval.championship.load
- python -m eval.run_eval

To regenerate the Markdown report after new runs, redirect JSON to the corresponding files beneath eval/championship, retaining historical baseline files, then run python -m eval.championship.evidence_report. Do not rerun freeze.py over an existing corpus.

From frontend: npm ci; npm run build; npm test; node --test tests/*.mjs. Install Playwright and Chromium on a normal machine for local browser validation. The diagnostic React/Tailwind transform and jsdom/ASGI workflow used pre-existing cached pure-JS dependencies here; not Vite or a browser. Offline npm ci failed (missing package cache), actual Chromium launch failed (wrapper exists but binary absent), so full build/Vitest/real-browser checks are pending. No Bandit/pip-audit/Hypothesis/coverage tool execution claimed; installed packages were checked and not available. Manual source review and tests are not equivalent to those audits.

## 3–5 minute judging demo
1. Problem: unsupported assumptions cause scope disputes. Explain three original differentiators.
2. Paste "Build a website. Add a contact form. Budget is INR 5000. We have a meeting tomorrow. Build a website." Click Analyse locally. Show explicit local mode, skipped clause review, traceable evidence, source offsets and deduplication.
3. Enter client clarification "Budget is INR 6000." Reanalyse. Show conflicting budgets, new/changed items and mandatory review decisions.
4. Review all proposed changes and export JSON. Show traceability, analysis mode and revision history. Explain human acknowledgement is not client approval.
5. Show the generated evidence report. Discuss the 11 initial false confirmations, repairs and fresh diagnostic. State limits (synthetic, not independently annotated; real provider/browser and interviews pending).

## Judge questions
- Why not a plain chatbot? Evidence existence, scope checks, deterministic projection and per-change review enforce boundaries in code. Live comparative performance is not yet established.
- Is it hallucination-free? No. Rules catch specified defects and require review; real semantic entailment and selection remain imperfect.
- Does local mode use AI? No. Bounded rules, explicit omission metadata, no key.
- Is it production-ready? No public deploy or real-browser build verified here; local test evidence is provided.
- What does 100% mean? Only the controlled candidate diagnostic after repair and fresh correlated-template screening. Not real-world extraction accuracy.

## Remaining high priorities
1. Install and verify actual production Vite build, full Vitest and Playwright desktop/mobile browser workflow, including local mode.
2. Both team members independently annotate 20–30 consented/anonymised requests (proposal) and expand toward 200 genuinely diverse examples. Freeze independent holdout; evaluate real provider and plain chatbot under same budget/prompt.
3. Execute timed user testing; record question quality and satisfaction without fabricated feedback.
4. Run dependency and code security tools and networked multi-worker local load tests. Review reverse-proxy logging, caches, rate limits.
5. Verify exact three Round 2 promised improvements and deployment only when requested.
