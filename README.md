# BriefReady

**Clarify before development. Verify before committing. Build with confidence.**

BriefReady is a project clarification tool by **Team Cyber Twins**, Sri Sivasubramaniya Nadar College of Engineering.

| Link | URL |
| :--- | :--- |
| Live App | https://breif-ready-nu.vercel.app/ |
| Repository | https://github.com/aditya-elite/BreifReady |

---

## Problem

Vague client requests lead to silent assumptions, scope disputes and rework.

## Solution

BriefReady turns a client message into an editable brief. Each item is **Confirmed**, **Unclear** or **Missing**, or recorded as **Excluded** when the client says they do not want it. Everything except Missing links to the client's exact words.

---

## Features

- **Evidence highlighting** — Confirmed and Unclear items link directly to the client's exact words.
- **Ambiguity and conflict detection** — Flags ambiguous and conflicting statements in client input.
- **Editable brief and deliverables checklist** — Review and edit the brief alongside a deliverables checklist.
- **Prioritised client questions and traceability** — Lists prioritised questions for the client with requirement traceability.
- **Local rule-based mode** — Runs without an API key.
- **Change management** — Compares a new client message with current requirements and suggests new wording. The user approves, rejects or asks the client, with undo, history, stated and inferred impact, and a downloadable HTML change-impact report. An approval that would overwrite a newer or conflicting change needs an extra confirmation. No cost or time estimates are provided.
- **Current scope** — Its own tab. Shows the analysis plus every approved change, with status counts, readiness, deliverables, dependencies, open questions, search, a copyable current brief and CSV/JSON export.
- **Acceptance criteria and test cases** — Given/When/Then where a success condition is known, linked to requirements, with review, manual results per requirement version, notes and an archive for removed requirements. Exports to CSV, JSON, a Markdown test plan and Gherkin.
- **Language check (partial support)** — Partial support for English, Hindi, Tamil, Hinglish and Tanglish. Some sentences are misread or missed, so readings need human confirmation. Original wording is kept.
- **Browser projects** — Projects save in the browser and can be exported and imported.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic |
| LLM | Configurable (OpenAI-compatible, Anthropic or Gemini) |
| Hosting | Vercel (Frontend), Render (Backend) |
| Persistence | No database or login |

---

## API

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check |
| `POST` | `/analyze` | Analyze a client message |
| `POST` | `/analyze/local` | Run local rule-based analysis without an API key |
| `POST` | `/language/interpret` | Language check (partial support for English, Hindi, Tamil, Hinglish and Tanglish) |
| `POST` | `/changes/reconcile` | Compare a new client message with current requirements |
| `POST` | `/tests/generate` | Generate acceptance criteria and test cases linked to requirements |

---

## Local Setup

### Prerequisites

- Node 18+
- Python 3.11+

### Backend

```bash
cd backend
python -m venv venv
# Activate the virtual environment:
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY`.

```bash
uvicorn app.main:app --env-file .env --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
```

Copy `.env.example` to `.env` and run:

```bash
npm run dev
```

---

## Measured Accuracy (Built-in Rules)

All labels were written by an AI model and have not been reviewed by a person. AI mode has only been spot-checked, not measured.

| Set | Change type | Target requirement |
| :--- | :--- | :--- |
| 130 sealed messages, 148 changes (first run) | 93% (137/148) | 94% (139/148) |
| 46 harder messages, 58 changes, before the rules were adjusted to them | 74% (43/58) | 88% (51/58) |
| 60 older messages, now used for development | 63% (38/60) | 90% (54/60) |

The sealed messages were written before the rules were changed, but by the same AI model that then changed them, so expect lower accuracy on real client messages. The other two sets have harder, more indirect wording and are the better guide. Details, per-language results and commands are in the [product documentation](docs/PRODUCT_DOCUMENTATION.md#11-measured-results).

---

## Limitations

- **Partial multilingual support:** Multilingual support has been tested and is partial; it is not full or accurate multilingual support, and some sentences are misread or missed. Readings require human confirmation.
- **Unmeasured AI mode:** AI mode was tried with a real model on two synthetic messages only. AI test generation has not been tried with a real model.
- **Manual change-type review:** The detected change type must be checked by the user.
- **Browser-only storage:** Saved projects stay in one browser.
- **Baseline views:** The Requirements and Advanced tabs keep the first analysis. Use the **Current scope** tab for the approved state.

---

## Documentation

- [Product documentation](docs/PRODUCT_DOCUMENTATION.md): architecture, trust boundaries, workflows, evaluation, security and roadmap
- [Automated checks](.github/workflows/ci.yml): tests, build and browser checks without any provider key
- [Demonstration and usability guide](docs/DEMO_AND_USABILITY.md)

---

## Team Cyber Twins

| Member | Role |
| :--- | :--- |
| Aakash B | Team Leader, AI and Backend |
| Aditya Annamalai | Frontend, UI/UX |

Sri Sivasubramaniya Nadar College of Engineering
