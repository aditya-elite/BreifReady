> Historical snapshot. See [product documentation](PRODUCT_DOCUMENTATION.md) for current results. Scripted results cover deterministic processing only. The 200 and 40 templated cases are regression checks and cannot establish real-model accuracy.

# BriefReady: final local engineering upgrade
This source archive was the recommended local build at the time. No deployment, external provider calls, paid services or model downloads were performed.

## What changed
* Literal language identity (Tamil, Hindi, English and other recognized languages), explicit actor/action pair guards, new/existing-system distinction, phase 2+ review, clause-local exclusions, currency ambiguity, actor-specific platform conflict detection, canonical numeric verification including decimal/binary storage sizes, range caution and alternate bound wording.
* Confirmed deliverables use the semantic, quantitative and contextual guards; independently tested through the scripted full pipeline.
* Searchable graph neighborhood diagram with keyboard-selectable nodes and accessible relationship-list fallback; inferred links remain marked.
* Source-linked proposed acceptance steps with numeric Given/When/Then-style test checks where a confirmed title contains a recognized measurement. Not client-approved acceptance criteria.
* Change review includes question and deliverable changes and project type, not just requirement changes; subsequent reanalysis requires review or rejection. The last 12 revision records are retained in memory, including rejected candidates, and included in JSON export. No permanent storage.
* Plain text and Markdown include scope decisions, inferred dependencies and proposed acceptance tests. Print/Save PDF uses browser print and a text-only layout from the review-gated brief. Browser rendering is not verified here.
* Optional model loader now requires local safetensors, no remote model code or download. Still not executed here.

## Measured results
All tests were run in the restricted local environment with preavailable Python test packages. No live LLM inference.
| Check | Result |
|---|---|
| Backend automated suite | 359 passed |
| Dependency-free frontend tests | 11 passed |
| Frontend JS/JSX syntax | 36 files parsed |
| Core scripted pipeline | 26/26 completed |
| Existing 60-case diagnostic | 60/60 |
| New 30-case synthetic diagnostic, previous source | 19/30 |
| New diagnostic after initial fixes | 29/30 |
| New diagnostic after additional fix | 30/30 |
| Additional 15-case synthetic probe, before last fixes | 13/15 |
| Additional probe after fixes | 15/15 |

The new 30 and 15 case diagnostics are developer-authored and used for tuning. They are regression evidence, not an independently annotated benchmark. The original 26-case scripted pipeline remains at 90.3% precision, 94.2% recall, 90.8% classification and 0% false-confirmed rate for its 43 confirmed predictions; unchanged. No extrapolation to real clients is justified.
The original 20-case reevaluation had 14/20 matches; the new automated regression tests cover the relevant failures at candidate and pipeline level. Mixed-currency alternatives are treated as a pipeline conflict, not a standalone quote mismatch.
Raw results are in backend/eval, including the 30-case previous-source comparison and both pre-last-fix outputs. Test logs are in docs.

## Local execution and release gate (Windows or Linux)
Follow README to install the backend virtual environment and frontend npm dependencies locally. In backend: python -m pytest; python -m eval.run_eval; python -m eval.safety_suite (or PYTHONPATH=. python eval/safety_suite.py); python -m eval.final_diagnostic; python -m eval.post_fix_probe. In frontend: npm ci; npm run test; npm run test:provenance; npm run build; npm run dev. Run backend using the documented uvicorn command. Explicitly select sample mode if demonstrating without provider credentials. Never present a sample as live output.
1. Run npm ci and full Vite/Vitest suite on your machine with network access. This environment's offline npm install failed on uncached dependencies, so neither a full browser test nor build passed here.
2. Test the UI at desktop/mobile widths, keyboard navigation, graph selection, clarify/review/reject, revision export and print.
3. Run a fresh provider-backed workflow only with your authorized key and budget. Run the structured comparisons on genuine anonymized client requests; independent annotators should label before analysis. Do not tune against test cases until initial results are recorded.
4. Optionally install compatible CPU NLI dependencies/model with a suitable license, then benchmark model quality, latency and memory. The local adapter is opt-in and never promotes scope; local files only with safetensors.
5. Confirm the originally planned improvements and real-user feedback. Deployment remains out of scope.

## Remaining limitations
Deterministic checks cannot prove arbitrary entailment or detect every semantic/temporal conflict; range parsing is deliberately conservative; numeric normalization is not arbitrary unit conversion. Actor/action pairing is limited to explicit grammatical patterns, not full semantic role labeling. Mixed currencies are flagged for review, not automatically converted. Graph dependency suggestions are heuristic, not a complete knowledge graph. Revision history is bounded, local and nonpersistent, and acknowledgement is aggregate draft review, not contractual approval. Test setup, approved acceptance criteria and true supersession workflows need human decisions. The frontend has syntax and isolated logic checks but the full actual build and print/browser behavior are not verified. NLI model, live extraction, genuine user validation, penetration test and an independently labelled held-out benchmark remain outstanding. No 95+ score is guaranteed.
