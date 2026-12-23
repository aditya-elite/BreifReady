# BriefReady Round 2 QA

This local revision preserves the existing architecture, provider boundary and human review. No new runtime dependencies, provider calls, automatic sending, request storage or deployment were added. See [verification](HOW_WE_VERIFY.md) and [file changes](CHANGES.txt).

## Changes

- Results start with the summary, highlighted source, grouped requirements, brief, questions and client message. Native details and summary controls keep intelligence, readiness, graph and matrix inside Advanced analysis, initially closed.
- Missing shows five entries ranked by linked question priority with stable ties. The expansion control reports its state. Copies still use the full data. The message has at least ten rows and Analyse another request uses the shared action styling.
- Nine English hedge expressions can downgrade a tentative commitment to Unclear with “Stated tentatively” and a question. Tests cover separate clauses, clear support and unrelated quotes.
- Fixed versus flexible budgets, conflicting admin or payment instructions and competing delivery dates retain both quotes and ask for a single decision. A simple scope with five or more recognized features produces a warning. It is excluded from hard conflict counts.
- Four cases cover the new rules together. Admin and payment share one request. Conflict scoring now checks the labelled topic, including known aliases. False confirmations can be inspected by case.

## Execution record

| Check | Championship | Updated |
|---|---|---|
| Backend pytest | 391 passed | 436 passed, one Starlette deprecation warning |
| Node provenance | 21 passed | 21 passed |
| Vitest | Blocked | Blocked, two new tests unexecuted |
| Production build | Blocked | Blocked |
| Diagnostic React DOM and ASGI | No new baseline | 14 checks passed |
| Browser at 1400 and 390 pixels | No new baseline | Chromium launch failed |

The supplied Windows npm binaries could not execute on Linux. Direct invocation lacked the native Linux Rollup package. The offline cache could not complete npm ci. Vitest now excludes tests/** and retains default exclusions. The diagnostic transform and jsdom exercised sample loading, highlighting, edits, copied output and review controls. A missing Chromium executable prevented real clipboard, layout, keyboard and overflow verification. The intermediate phase4 log includes failures corrected before the final backend run.

## Scripted evaluation

| Metric | Original 26 | Updated on same 26 | Updated on 30 |
|---|---:|---:|---:|
| Requirement precision | 90.3% | 90.3% | 91.7% |
| Recall | 94.2% | 94.2% | 95.1% |
| Classification accuracy on matches | 90.8% | 90.8% | 92.2% |
| Quote validity | 95.9% | 95.9% | 96.4% |
| False confirmations | 0/43 | 0/43 | 0/49 |
| Labelled conflicts detected | 3/3 | 3/3 | 7/7 |
| Pipeline errors | 0 | 0 | 0 |

See qa/baseline.json, qa/same26.json and qa/after.json. There were no baseline false confirmations to repair in the final output. Tests deliberately propose unsafe confirmations to exercise the rules. The expanded percentages reflect different cases. Scripted runs measure deterministic layers only. The two templated screening regressions passed 200/200 and 40/40. They cannot establish independent accuracy. The bundled last_run_live.json predates this work. No authorized provider key was available for a fresh live run.

## Judging readiness

| Criterion | Max | Evidence | Remaining gap |
|---|---:|---|---|
| Core workflow | 30 | Sample through highlighting, edit and copy in DOM tests | Real browser and live provider path |
| Technical depth and reliability | 25 | 436 backend tests, 21 provenance tests, targeted downgrade and conflict checks | Heuristic boundaries, independent validation and production build |
| Progress against plan | 20 | Implemented workflow and reproducible case files | Interviews, timed comparison and independent labels remain outstanding |
| Three named improvements | 15 | Evidence-backed extraction, context-aware ambiguity and controlled generation per Championship release notes | Validate with independent requests and human review |
| Usability | 10 | Simpler order, native disclosure and complete copies | Verify phone layout, keyboard access and task completion with users |

These are official weights. No judge score was measured.

## Three-minute demo

**0:00–1:00 · Request and requirements.** Load Sample Request and identify it as scripted. Click a Confirmed quote to highlight its source. Contrast an Unclear decision with a Missing item. Expand the list and collapse it again.

**1:00–2:00 · Project brief.** Show which requirements entered scope and which await confirmation. Edit the overview and finish editing. Revisit the highlighted wording and status to show that editing prose grants no authority.

**2:00–3:00 · Client follow-up.** Read one question tied to an unresolved decision. Copy the questions and the message into a temporary local editor. Explain that the user reviews and sends it manually. Keep Advanced analysis closed.

## Reproduction

Use the README setup. In backend run `python -m pytest` and `python -m eval.run_eval`. The latter writes eval/last_run_scripted_v2.json. With a separately authorized backend provider credential, `python -m eval.run_eval --live` writes eval/last_run_live_v2.json and may incur charges. Keep credentials out of the repository.

In frontend run `npm ci`, `npm test`, `npm run test:provenance` and `npm run build`. For diagnostics use `node qa/diagnostic-build.cjs`, `node qa/dom-smoke.cjs` and `python qa/browser-smoke.py` with the backend Python environment and Playwright Chromium installed. These diagnostics use transformed source. Repeat the three-panel demo on the production preview before judging.
