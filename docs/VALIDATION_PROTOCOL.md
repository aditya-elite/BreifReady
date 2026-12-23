# Local validation, competition demo and security review
## Live comparison (requires authorization)
1. Collect consented anonymized requests; exclude passwords, private personal data, credentials or confidential content. Both teammates label expected requirement text/status, verify evidence and preregister conflict/missing lists independently; reconcile disagreements before opening test outputs.
2. Freeze inputs, gold IDs, labels, model name/version and parameters. Record budget and authorize API usage first.
3. Run a plain chatbot prompt: "Generate a project brief, deliverables and clarification questions from this request." Preserve its actual response; have both annotators map proposed commitments to gold IDs. Do not force unsupported statements into the gold list.
4. Run existing structured extraction with the same provider and settings. Record raw extraction and final pipeline results using the existing evaluation harness and raw metrics. Evaluate each gold case's TP/FP/FN, status, evidence and semantic support. If a live comparison is not authorized, leave cells blank.
5. If local NLI is installed, compare off/on using the same candidates. Record actual model/threshold/loading time and CPU/RSS separately. Do not tune on held-out data.
6. Report confusion matrices, precision/recall/F1, false confirmations among accepted proposals, missing relevance, latency and failures with denominators. Label all synthetic vs real and scripted vs live.

## Real-user study form (unfilled)
Participant code (no names): ____; role: ____; consent received: ____.
Request code: ____; condition order randomized: ____.
Manual/plain chatbot time to actionable open questions: ____ seconds.
BriefReady time to actionable open questions: ____ seconds.
Relevant questions: ____ / gold ____.
Unsupported commitments: ____.
Completed review/export: Yes / No.
Ease of use (1–5): ____; trust (1–5): ____; usefulness (1–5): ____.
Observed friction: ____; open feedback: ____.
Recruit 5–10 consenting target users if feasible. Alternate condition order and request assignments. Report number observed, median and range; don't generalize small samples. No observations have been collected.

## Judge demo script (no deployment)
1. Open local application and explicitly labelled sample. Show source quote highlighting and the three original differentiators.
2. Submit an authorized live request if budget and provider configured; otherwise use only labelled sample or explicitly scripted QA replay. Never claim scripted is live.
3. Show traceability matrix, verification check failure, numeric constraint and inferred graph dependency.
4. Enter a client clarification, compare changes, make every per-item review decision. Explain that rejecting a candidate restores baseline; no automatic mixed merge.
5. Export the reviewed brief and CSV. Explain that verified status means bounded source support, not a contract.
6. Present the 45-case frozen diagnostic confusion matrix and 26 scripted pipeline metrics with the exact limitations. Show a real comparator only if executed. The three remaining frozen failures are open evidence, not concealed.

## Security review
Verified: strict Pydantic input/output schema; source and referential validation; exact confirmed-scope projection; existing API tests for input length/control characters, rate limiting, CORS, safe errors and logging; React text rendering; formula-safe CSV cells (automated test); server-only credentials; optional local NLI uses local files, no remote code, safetensors. Model inference serialized. No real .env or private key file included.
Unverified: independent penetration test, SAST/dependency CVE scan against current advisory feeds, actual proxy configuration, production traffic/flooding, live provider prompt-injection resistance, real browser XSS/clipboard security, real model memory pressure. No enterprise-security claim. Input sent to configured external provider when enabled; warn users not to submit sensitive information. Session history is temporary in memory. CSV/JSON copies may still contain client text; review before sharing.
