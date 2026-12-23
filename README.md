# BriefReady

**Clarify before development. Verify before committing. Build with confidence.**

BriefReady is an evidence-backed project clarification and requirement verification web application built by **Team Cyber Twins** (Sri Sivasubramaniya Nadar College of Engineering).

Instead of generating assumptions, BriefReady turns an unstructured client request into an editable, evidence-backed project brief—separating **Confirmed** requirements from **Unclear** and **Missing** details, with every confirmed/unclear item tied to the client's exact words.

---

## The Problem

Freelancers, independent developers, and small teams frequently receive short, vague project requests (e.g., *"Build a modern website quickly"*). Because key details—like visual style, page count, hosting, content ownership, and deadlines—are missing, developers often fill in the gaps with silent assumptions, leading to scope disputes and costly rework.

## The Solution

Paste a raw client message into BriefReady and get:
* **Requirement Classification:** Splits the request into **Confirmed** (explicitly stated), **Unclear** (vague or ambiguous), and **Missing** (relevant decisions not mentioned).
* **Evidence-Backed Extraction:** Every Confirmed and Unclear item includes a verbatim quote from the original request, verified in Python and highlighted using UTF-16 character offsets. Missing items never carry invented quotes.
* **Context-Aware Ambiguity Detection:** Flags vague terms (e.g., *"modern"*, *"ASAP"*) and identifies the specific clarification needed.
* **Controlled Brief Generation:** Assembles an editable project brief where only Confirmed items enter the scope, while Unclear and Missing items are explicitly marked **"To be confirmed"**.
* **Deliverables Checklist:** Lists concrete deliverables linked to requirements, clearly tagging inferred items as *"Suggested — requires client approval"*.
* **Prioritised Clarification Questions:** Generates ready-to-send High/Medium/Low priority questions for the client.
* **Inline Editing & One-Click Copy:** Edit any output directly and copy the brief or questions to your clipboard.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React.js, Tailwind CSS |
| **Backend** | Python, FastAPI |
| **AI & Validation** | External LLM API (JSON-schema structured output), Pydantic, Python Evidence Verifier |
| **Deployment** | Vercel (Frontend), Render (Backend) |
| **Storage** | Stateless (no database; client requests are processed in memory and not stored) |

---

## Architecture & Verification Pipeline

1. **Input Validation:** FastAPI + Pydantic validate request length, type, and control characters with per-IP rate limiting.
2. **Structured LLM Analysis:** A single schema-constrained LLM call extracts requirements, classifies them (`CONFIRMED` / `UNCLEAR` / `MISSING`), flags vague terms, and drafts clarification questions.
3. **Deterministic Evidence Verification:** Python searches a normalised copy of the text, maps matches back to the unmodified original text via a character-index map, and converts positions to UTF-16 code units for exact JavaScript highlighting. Failed quotes are demoted and flagged.
4. **Controlled Brief Assembly:** A deterministic backend template builds the brief so unconfirmed assumptions never enter the confirmed scope.

---

## Local Setup

### Prerequisites
* Node.js (v18+)
* Python (3.11+)
* An LLM API key

### 1. Clone the repository
```bash
git clone https://github.com/aditya-elite/BreifReady.git
cd BreifReady
```

### 2. Backend Setup
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the `backend/` folder (copy from `backend/.env.example`; never commit this file):
```env
LLM_PROVIDER=openai
LLM_MODEL=your_model_id_here
LLM_API_KEY=your_api_key_here
# Optional for OpenAI-compatible providers:
# LLM_BASE_URL=https://api.example.com/v1
# LLM_STRUCTURED_OUTPUT=json_schema
```

Run the FastAPI server:
```bash
uvicorn app.main:app --env-file .env --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
```

Create a `.env` file in the `frontend/` folder (copy from `frontend/.env.example`):
```env
VITE_API_BASE_URL=http://localhost:8000
```

Run the development server:
```bash
npm run dev
```

---

## Team Cyber Twins

* **Aakash B** — Team Leader | AI & Backend Developer
* **Aditya Annamalai** — Frontend Developer | UI/UX Designer

*Institution: Sri Sivasubramaniya Nadar College of Engineering*
