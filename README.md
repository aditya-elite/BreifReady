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

BriefReady turns a client message into an editable brief. Each item is classified as **Confirmed**, **Unclear** or **Missing**, and Confirmed and Unclear items link to the client's exact words.

---

## Features

- **Evidence highlighting** — Confirmed and Unclear items link directly to the client's exact words.
- **Ambiguity and conflict detection** — Flags ambiguous and conflicting statements in client input.
- **Editable brief and deliverables checklist** — Review and edit the brief alongside a deliverables checklist.
- **Prioritised client questions and traceability** — Lists prioritised questions for the client with requirement traceability.
- **Local rule-based mode** — Runs without an API key.
- **Change management** — Compares a new client message with current requirements. The user approves, rejects or asks the client, with undo, history, direct and indirect impact, and a downloadable HTML change-impact report. No cost or time estimates are provided.
- **Current scope** — Shows the analysis plus every approved change, with status counts, readiness, deliverables, dependencies, open questions, search, a copyable current brief and CSV/JSON export.
- **Acceptance criteria and test cases** — Given/When/Then where a success condition is known, linked to requirements, with review, manual results and notes. Exports to CSV, JSON, a Markdown test plan and Gherkin.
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

## Measured Accuracy (Change Detection Rules)

Measured using the built-in rules on **60 unseen messages** with AI-written labels not reviewed by a person.

| Metric | Result |
| :--- | :--- |
| Change type | 45% (27/60) |
| Target requirement | 68% (41/60) |
| Clear message reported as uncertain | 13/34 |
| Ambiguous message reported as clear | 3/26 |
| Ambiguity detected | 23/26 |
| Contradictions detected | 3/10 |
| Raised contradictions that were correct | 3/4 |

---

## Limitations

- **Partial multilingual support:** Multilingual support has been tested and is partial; it is not full or accurate multilingual support, and some sentences are misread or missed. Readings require human confirmation.
- **Unmeasured AI mode:** AI mode for change management and test generation has not been measured with a real model.
- **Manual change-type review:** The detected change type must be checked by the user.
- **Browser-only storage:** Saved projects stay in one browser.
- **Baseline views:** The summary counts, Advanced tab and its traceability export describe the first analysis. Use **Current scope** on the Changes tab for the approved state.

---

## Documentation

- [Product documentation](docs/PRODUCT_DOCUMENTATION.md): architecture, trust boundaries, workflows, evaluation, security and roadmap
- [Demonstration and usability guide](docs/DEMO_AND_USABILITY.md)

---

## Team Cyber Twins

| Member | Role |
| :--- | :--- |
| Aakash B | Team Leader, AI and Backend |
| Aditya Annamalai | Frontend, UI/UX |

Sri Sivasubramaniya Nadar College of Engineering
