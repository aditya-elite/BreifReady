# BriefReady — product documentation

Team Cyber Twins, Sri Sivasubramaniya Nadar College of Engineering.
Live application: https://breif-ready-nu.vercel.app/ · Source: https://github.com/aditya-elite/BreifReady

## 1. Overview

**Problem.** Client requests arrive as short, informal messages. Gaps get filled with silent assumptions, and later changes are absorbed without anyone noticing what else they affect.

**Users.** Freelancers, developers, designers and small software teams.

**What BriefReady does.** It turns a client message into a brief in which each item is Confirmed, Unclear or Missing, then keeps that scope under control as the client changes it.

| Status | Meaning |
| :--- | :--- |
| Confirmed | Stated and supported by the client's words |
| Unclear | Tentative, vague, conflicting or weakly supported |
| Excluded | The client plainly refused it. Sent by the API as an Unclear item with `is_exclusion`, so it can never enter confirmed scope |
| Missing | A relevant decision the message does not contain |

## 2. Features

- Evidence-backed analysis with source highlighting; AI-assisted or local rules.
- Ambiguity and conflict detection, prioritised client questions, editable message drafts.
- Editable brief, deliverables checklist, readiness, dependencies and traceability.
- Requirement change management with approval, undo, history and impact.
- Current scope view with search, open questions, a copyable current brief and exports.
- Acceptance criteria and functional test specifications with review and manual results.
- Reading of English, Tamil, Hindi, Tanglish and Hinglish (partial).
- Cancel a running comparison or test generation; one automatic retry after a network or gateway failure (not for any AI request, which could be billed twice).
- Local mode separates feature lists and independent statements into individual requirements, in all five supported language styles, and recognises budgets, delivery dates and refusals.
- Save in the browser, export and import.

## 3. Architecture

```mermaid
flowchart LR
  U[User browser<br/>React] -->|client text| A[FastAPI<br/>validation and rate limits]
  A --> L[AI provider<br/>optional]
  A --> R[Local rules]
  L --> V[Python verification]
  R --> V
  V -->|structured result| U
  U --> S[(Browser storage<br/>projects)]
```

The backend is stateless. There is no database or login.

**Stack.** React, Vite, Tailwind CSS; Python, FastAPI, Pydantic; OpenAI-compatible, Anthropic or Gemini adapters; Vercel and Render.

## 4. API

| Endpoint | Input | Output |
| :--- | :--- | :--- |
| `GET /health` | — | service status |
| `POST /analyze`, `/analyze/local` | `text` | verified requirements, brief, questions, deliverables |
| `POST /language/interpret` | `text`, `mode` | clauses with language, meaning, values, uncertainty (rules only) |
| `POST /changes/reconcile` | `text`, `requirements[]` (up to 80), `mode` | change proposals |
| `POST /tests/generate` | `requirements[]` (1–80), `mode` | criteria, tests, gaps |

Schemas reject unknown fields. `mode` is `rules` (no API key) or `ai`.

## 5. Trust boundaries and evidence

- Model output is untrusted candidate data. Python checks it.
- Quotations must be found in the original text; highlight positions are UTF-16 offsets into that text.
- An item is never Confirmed when the clause that holds its quotation refuses, doubts or postpones it, in English, Hindi, Tamil, Hinglish or Tanglish.
- A model's own explanation of a stated feature ("the website must allow users to...") is removed instead of costing the feature its Confirmed status. This happens only when the title passes every check by itself and the explanation adds no figure, product, language, refusal, option or special kind of the feature.
- A matching quotation is necessary but not enough: dates, budgets, quantities, technologies, tentative wording and exclusions are also checked.
- In the change workflow, AI proposals need a verbatim quote; unknown requirement IDs are dropped; introduced numbers are withheld; uncertainty found by rules is kept.
- Nothing changes scope until a person approves it. BriefReady sends nothing to clients.

## 6. Requirement lifecycle

```mermaid
flowchart TD
  M[Client message] --> B[Baseline analysis]
  B --> C[Current scope]
  F[Follow-up message] --> P[Proposals]
  P -->|approve| C
  P -->|reject| H[History]
  P -->|ask client| Q[Waiting]
  C --> T[Criteria and tests]
  C -->|later change| X[Linked tests marked outdated]
```

The first analysis is never edited. The current scope is derived from it plus approved changes, so pending and rejected proposals have no effect. Requirement IDs stay stable, each change adds a version, and undo works newest first for each requirement.

### Change management

Types: addition, modification, removal, contradiction, clarification, unclassified. A refusal followed by a named alternative for the same item ("payment venda, cash on delivery mattum podhum") is shown as one linked replacement. Making something optional, postponing it or limiting it counts as a modification. Text aimed at the software ("ignore previous instructions") is set aside as unclassified; neighbouring requests, even in the same sentence, are still read. Repeated instructions are flagged. An instruction that matches several requirements can be split into one decision for each.

A different value is a modification only when the client asks to set it ("Budget 60,000 kar do"). Without such wording ("our budget is 60,000") it is a contradiction, and approving it needs an extra confirmation. The same confirmation is needed when the requirement changed after the message was compared, or when another undecided change affects it. An old proposal cannot bring back a removed requirement. In AI mode, a plain refusal is always treated as a removal, even if the model calls it a modification.

Counts of admins, users, products, branches, languages and photos (digits or number words), money ranges, and budgets written as words such as "two lakh" are compared as values.

A contradiction is also raised when one message gives two different budgets or dates for the same item, or names a different framework, platform builder, database or single mobile platform without saying it replaces the recorded one. No side is chosen.

After approval, open questions and checklist gaps about a removed feature are retired, as is the gateway question once payment is cash on delivery only. Undo restores them.

### Impact analysis

Deliverables, requirements linked by the client's own wording ("payment only after login"), inferred links, linked criteria and tests, and possible budget or deadline effects. Inferred links are labelled. No cost, effort or time is estimated.

## 7. Acceptance criteria and tests

Built from confirmed or approved requirements. Known feature types get a Given/When/Then condition plus suitable negative, validation, boundary or error cases, labelled as suggestions. Vague words produce a question for the client instead of an invented threshold. Budget and deadline get no functional test.

Results (not run, passed, failed, blocked) and notes are entered by a person. Editing a test or its criterion resets the result. Coverage figures describe specifications, not executed code. Gherkin export includes only criteria that still have their generated Given/When/Then.

## 8. Multilingual reading

Script detection, clause splitting, cue words, concept matching with one-letter typo tolerance, value extraction, then human review. The original wording is never replaced. This is not a translator and coverage is partial; see the measurements below.

## 9. Security and privacy

- Provider keys stay on the backend.
- Request size limits, rate limits, CORS allow-list, strict schemas; client text is not written to logs.
- Exports escape HTML and neutralise spreadsheet formulas; imported projects are checked field by field, and their quotes must appear in the client text they contain.
- The server does not start with a wildcard origin or a limit below 1, and refuses to send the provider key over plain HTTP.
- Projects stay in one browser. **In AI mode, client text is sent to the configured provider.**
- Prompt injection is reduced, not eliminated: differently worded or translated attacks can pass the pattern check. Human approval is the final control.

## 10. Installation and testing

See the README for setup and `.env.example` files for configuration.

```bash
cd backend && pytest -q
python -m eval.run_eval && python -m eval.safety_suite
python -m eval.lifecycle.run --out results.json        # sealed sets, rules
python -m eval.lifecycle.run --set challenge           # the smaller, harder set
python -m eval.lifecycle.run --ai --out live.json      # your provider; uses credit
python -m eval.multilingual.run eval/multilingual/holdout.json
cd ../frontend && npm test && npm run test:provenance && npm run build
npm run test:demo && npm run test:lifecycle && npm run test:e2e   # running app and Playwright needed; steps are at the top of the script
```

To have a person check benchmark labels in a spreadsheet, see `backend/eval/multilingual/review.py`.

## 11. Measured results

| Check | Before | Now |
| :--- | ---: | ---: |
| Backend tests (Python 3.11 and 3.13) | 621 passed | 679 passed |
| Frontend tests | 173 passed | 176 passed |
| Provenance tests | 21 passed | 21 passed |
| Browser workflow, Chromium, 1440/1024/768/390/320 px, local rules | 155 passed | 155 passed |
| Browser lifecycle, Chromium, 1440x900, 1280x800, 768x1024, 390x844, local rules | 164 passed | 164 passed |
| Three demonstration workflows, Chromium, 1440x900 and 390x844, local rules | did not exist | 52 passed |

**No figure below was checked by a person, and none measures AI mode.** In the test table, "Before" is commit `f31d22d`. In the sealed-set tables it is commit `4d9dcd0`, scored with the same script.

### Sealed set

130 messages with 148 expected changes, and 30 first requests, in five language styles (`backend/eval/lifecycle`). An AI model wrote and sealed them before changing the rules, then scored the new rules once. Later fixes left the change scores as they were and raised separate items confirmed from 49 to 50 of 55. The same model wrote both the messages and the rules, so real client messages will score lower.

| Change messages | Before | Now |
| :--- | ---: | ---: |
| Change type | 97/148 (66%) | 137/148 (93%) |
| Target requirement | 127/148 (86%) | 139/148 (94%) |
| Ambiguity: recall / precision | 25/25 and 25/36 | 25/25 and 25/27 |
| Contradiction: recall / precision | 19/24 and 19/31 | 22/24 and 22/22 |
| Every change in the message fully right | 78/130 (60%) | 115/130 (88%) |

| By language | Type before | Type now | Target now |
| :--- | ---: | ---: | ---: |
| English | 19/32 | 29/32 | 28/32 |
| Hindi | 20/29 | 29/29 | 28/29 |
| Hinglish | 18/28 | 24/28 | 27/28 |
| Tamil | 19/29 | 28/29 | 27/29 |
| Tanglish | 21/30 | 27/30 | 29/30 |

| First requests, local rules | Before | Now |
| :--- | ---: | ---: |
| Stated requirements confirmed as separate items | 8/55 | 50/55 |
| Confirmed items that should not have been | 0/8 | 0/50 |
| Refusals recognised | 0/10 | 10/10 |
| Uncertain items kept open | 4/13 | 13/13 |
| Quotes at the exact position | 39/39 | 82/82 |

### Challenge set

46 messages with 58 expected changes, 8 first requests and 19 model-style proposals (`backend/eval/challenge`), aimed at indirect contradictions, replacements, tentative wording, negation, several changes in one sentence and injected instructions. AI-written and sealed before this round of fixes. **Only the first column is a fair test of the rules:** the failures were then read and fixed, so the second column shows that the faults are gone, not accuracy on new wording. Labels that could be argued either way are listed in the file and were not changed.

| Challenge set | First run (`f31d22d`) | After the fixes |
| :--- | ---: | ---: |
| Change type | 43/58 (74%) | 56/58 (97%) |
| Target requirement | 51/58 (88%) | 58/58 |
| Contradiction: recall / precision | 11/18 and 11/12 | 16/18 and 16/16 |
| Ambiguity: recall / precision | 7/7 and 7/7 | 7/7 and 7/7 |
| Every change in the message fully right | 32/46 | 44/46 |
| Quotes at the exact position (messages) | 46/46 | 46/46 |
| First requests: stated items confirmed / wrongly confirmed | 17/19 and 0/17 | 19/19 and 0/19 |
| Model-style proposals: stated items wrongly downgraded | 8/9 | 0/9 |
| Model-style proposals: unsupported claims confirmed | 0/10 | 0/10 |

### Live provider spot check

Two calls on the deployed site at commit `f31d22d`, 29 December 2026, with synthetic text. The first analysis confirmed 1 of 6 stated requirements, because the model's added explanations failed the evidence check. The change comparison read a budget change and an addition correctly and called a refusal a modification; the rules flagged the disagreement. Both faults are fixed and covered by tests that imitate those answers. The fixed version has not yet been run against the live provider.

### Development sets

The rules were adjusted while looking at these messages, so they show progress, not accuracy on new wording. The 60 older messages were unseen when first published; their indirect wording makes them the harder set.

| Set | Type before | Type now | Target before | Target now |
| :--- | ---: | ---: | ---: | ---: |
| 60 older messages (`holdout.json`) | 27/60 | 38/60 | 41/60 | 54/60 |
| 60 development messages (`cases.json`) | 46/60 | 48/60 | 49/60 | 51/60 |
| 200 messages (`candidate_200.json`) | 167/200 | 199/200 | 191/200 | 199/200 |

On the 60 older messages only 3 of 10 contradictions are found: most are implied rather than stated.

Raw outputs are in `backend/eval/lifecycle/results` and `backend/eval/challenge/results`. The 30 scripted pipeline cases (`python -m eval.run_eval`) are unchanged.

Local server time over 100 requests, in process without network (median / 95th percentile): analysis 22 / 30 ms, change comparison 4 / 6 ms, test generation 3 / 4 ms. These times were measured at `f31d22d`. AI provider latency and accuracy, and cold-start time on the hosting service, have not been measured.

## 12. Known limitations

- The detected change type is often wrong on new wording, especially when the client implies a change without naming it. Check it before approving.
- Local analysis separates lists of short, independent items. Sentences with conditions, choices or shared words ("search and filter options") stay whole; budget ranges stay Unclear until one figure is agreed; and unrecognised wording is listed for review.
- The backend must be reachable, including for local mode. A free hosting server can take a while to wake.
- The Requirements and Advanced tabs and the traceability export describe the first analysis; use Current scope.
- No task or source-module records, no shared storage, no automatic test execution.
- Cancelling stops the browser waiting; a provider call already sent may still finish on the server.
- Not verified: Firefox, Safari, physical phones, screen readers, AI test generation with a real model.
- In AI mode, an English title for a Hindi or Tamil quotation is confirmed only for topics the language reader knows. Other titles stay Unclear.

## 13. Roadmap

1. Human-reviewed language labels, then a measured comparison of AI and rule reading.
2. Indirect wording ("guests pay when they arrive") that conflicts with a recorded requirement.
3. Current-scope versions of the advanced analysis views.
4. Accessibility and cross-browser testing.
5. Accounts and server storage, only if teams need shared projects.
