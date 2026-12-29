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
| Missing | A relevant decision the message does not contain |

## 2. Features

- Evidence-backed analysis with source highlighting; AI-assisted or local rules.
- Ambiguity and conflict detection, prioritised client questions, editable message drafts.
- Editable brief, deliverables checklist, readiness, dependencies and traceability.
- Requirement change management with approval, undo, history and impact.
- Current scope view with exports.
- Acceptance criteria and functional test specifications with review and manual results.
- Reading of English, Tamil, Hindi, Tanglish and Hinglish (partial).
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

Types: addition, modification, removal, contradiction, clarification, unclassified. A refusal followed by a named alternative for the same item ("payment venda, cash on delivery mattum podhum") is shown as one linked replacement. Making something optional, postponing it or limiting it counts as a modification. Text aimed at the software ("ignore previous instructions") is set aside as unclassified; neighbouring requests are still read. Repeated instructions are flagged.

### Impact analysis

Deliverables, directly dependent requirements, requirements further down the chain, linked criteria and tests, and possible budget or deadline effects. Inferred links are labelled. No cost, effort or time is estimated.

## 7. Acceptance criteria and tests

Built from confirmed or approved requirements. Known feature types get a Given/When/Then condition plus suitable negative, validation, boundary or error cases, labelled as suggestions. Vague words produce a question for the client instead of an invented threshold. Budget and deadline get no functional test.

Results (not run, passed, failed, blocked) and notes are entered by a person. Editing a test or its criterion resets the result. Coverage figures describe specifications, not executed code. Gherkin export includes only criteria that still have their generated Given/When/Then.

## 8. Multilingual reading

Script detection, clause splitting, cue words, concept matching with one-letter typo tolerance, value extraction, then human review. The original wording is never replaced. This is not a translator and coverage is partial; see the measurements below.

## 9. Security and privacy

- Provider keys stay on the backend.
- Request size limits, rate limits, CORS allow-list, strict schemas; client text is not written to logs.
- Exports escape HTML and neutralise spreadsheet formulas; imported projects are checked.
- Projects stay in one browser. **In AI mode, client text is sent to the configured provider.**
- Prompt injection is reduced, not eliminated: differently worded or translated attacks can pass the pattern check. Human approval is the final control.

## 10. Installation and testing

See the README for setup and `.env.example` files for configuration.

```bash
cd backend && pytest -q
python -m eval.run_eval && python -m eval.safety_suite
python -m eval.multilingual.run eval/multilingual/holdout.json        # rules
python -m eval.multilingual.run eval/multilingual/holdout.json --ai   # your provider; uses credit
cd ../frontend && npm test && npm run test:provenance && npm run build
```

## 11. Measured results

| Check | Result |
| :--- | :--- |
| Backend tests | 524 passed |
| Frontend tests | 140 passed |
| Provenance tests | 21 passed |
| Browser lifecycle checks, Chromium, 1440/768/390/320 px, local rules | 56 passed |

Change rules on 60 held-out messages (AI-written labels, not reviewed by a person):

| Language | Type | Target | Ambiguity found | Conflicts found |
| :--- | ---: | ---: | ---: | ---: |
| English | 5/12 | 10/12 | 6/6 | 1/2 |
| Tamil | 3/12 | 5/12 | 4/5 | 0/2 |
| Hindi | 7/12 | 4/12 | 5/5 | 0/2 |
| Tanglish | 5/12 | 11/12 | 4/5 | 0/2 |
| Hinglish | 7/12 | 11/12 | 4/5 | 2/2 |
| **Total** | **27/60 (45%)** | **41/60 (68%)** | **23/26** | **3/10** |

3 of 26 ambiguous messages were reported clear and 13 of 34 clear messages were reported uncertain. On the 60-message development set, which the rules were adjusted against, type is 46/60; it does not show how the rules perform on new wording.

Median local server time, measured in process without network: analysis 11 ms, change comparison 4 ms, test generation 4 ms. AI provider latency and accuracy have not been measured.

## 12. Known limitations

- The detected change type is often wrong on new wording, especially in Tamil and Hindi. Check it before approving.
- Local analysis keeps each sentence as one requirement, so write one request per sentence.
- The summary counts, Advanced tab and its traceability export describe the first analysis; use Current scope.
- No task or source-module records, no shared storage, no automatic test execution.
- In-progress requests cannot be cancelled, and failed requests are not retried automatically.
- Not verified: Firefox, Safari, physical phones, screen readers, AI mode with a real model.

## 13. Roadmap

1. Human-reviewed language labels, then a measured comparison of AI and rule reading.
2. Better Tamil and Hindi targeting.
3. Current-scope versions of the advanced analysis views.
4. Accessibility and cross-browser testing.
5. Accounts and server storage, only if teams need shared projects.
