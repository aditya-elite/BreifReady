# BriefReady

[Round 2 QA and demo](docs/ROUND2_QA.md) · [How we verify](docs/HOW_WE_VERIFY.md)

Scripted results measure deterministic processing only. The 200-case and 40-case templated sets are regression checks. Neither estimates independent real-model accuracy. No new live run was performed.

Stateless, evidence-backed project clarification. Paste a client request; get requirements split into
**Confirmed / Unclear / Missing**, every quote verified against the original text, a deterministic brief,
deliverables and client questions.

**Trust model:** the LLM only classifies and quotes. Python code verifies each quote, computes UTF-16 offsets,
demotes anything it cannot find, enforces the schema and writes the brief. Nothing is stored; logs hold
metadata only (time, status, input length, latency).

```
backend/   FastAPI + Pydantic v2 (Render)      frontend/   React + Vite + Tailwind (Vercel)
```

## Run locally

**Backend** (Python 3.11+)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # optional provider settings; no key for local rules
set -a && source .env && set +a
uvicorn app.main:app --reload --port 8000
pytest                      # current backend suite
```

**Frontend** (Node 18+)
```bash
cd frontend
npm install
cp .env.example .env        # VITE_API_BASE_URL=http://localhost:8000
npm run dev                 # http://localhost:5173
npm test                    # Vitest suite (requires normal npm install)
node --test tests/*.mjs      # pure JS suite
```
"Load Sample Request" works without a backend (clearly bannered as demo data).

**Analyse locally (no API key)** processes your own text using the local FastAPI rules engine. This is a bounded extractive mode, not live AI or a cached sample. It requires the running local backend but no network provider. See [the current upgrade report](docs/OFFLINE_UPGRADE.md) for verified results and limitations.

## LLM providers

| `LLM_PROVIDER` | Notes |
|---|---|
| `openai` | Chat Completions, native strict JSON schema. `LLM_BASE_URL` lets it talk to any OpenAI-compatible server. |
| `anthropic` | Forced single tool call carrying the schema. |
| `gemini` | `generateContent` with `responseSchema`; key sent in a header. |

### Using Adaption AI credits
Adaption documents an inference API at `https://api.prod.adaptionlabs.ai/api/v1` (Bearer key; it lists a
Chat Completions endpoint). I could not confirm from its docs whether it supports JSON-schema structured output,
so start in the safest mode and verify with one request:
```
LLM_PROVIDER=openai
LLM_BASE_URL=https://api.prod.adaptionlabs.ai/api/v1
LLM_API_KEY=<your Adaption key>
LLM_MODEL=<a model id from their Models page, e.g. glm-5.2>
LLM_STRUCTURED_OUTPUT=json_object   # try json_schema if supported; use none if json_object is rejected
LLM_TEMPERATURE=0.0                 # or "none" if the model rejects it
```
Whatever the provider, output must pass the same Pydantic and quote verification, or the API returns a safe
error. Weaker models will simply produce more demotions and `INVALID_MODEL_OUTPUT` errors.

## Deploy

**Backend on Render** (Web Service, root `backend`)
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`
- Env: everything in `backend/.env.example`; set `ALLOWED_ORIGINS` to your exact Vercel origin
  (no trailing slash).
- `--forwarded-allow-ips="*"` is acceptable on Render only because all traffic reaches the app through its
  proxy. Elsewhere, list the proxy IPs explicitly. The app reads `request.client.host` and never parses
  `X-Forwarded-For` itself.
- Rate limits are in memory, per instance, and reset on restart. Run one instance, and set a spending cap
  with your LLM provider as the real cost control.

**Frontend on Vercel** (root `frontend`, framework Vite)
- Env: `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`, `VITE_MAX_CHARS` matching `MAX_CHARS`.

## API
`POST /analyze` `{ "text": string, "project_type_override": string | null }` returns the verified response.
Errors: `{ "error": { "code", "message" } }` with codes `INVALID_INPUT` (422/413), `RATE_LIMIT_EXCEEDED` (429 +
`Retry-After`), `PROVIDER_TIMEOUT` (504), `PROVIDER_UNAVAILABLE` (503), `INVALID_MODEL_OUTPUT` (502).
`GET /health` returns `{"status":"ok"}`.

Regenerate the frontend sample after any schema change: `cd backend && python -m scripts.generate_sample`
(a test fails if it drifts).

## What Round 2 added
- **Three verification levels:** structural (Pydantic), exact quote existence (Python, UTF-16 offsets for every
  occurrence of a repeated quote) and a *conservative* semantic-support check. A quote that exists but does not
  plausibly support its requirement moves the item from Confirmed to Unclear with a "needs review" status. This
  is a heuristic (numbers, brand names, topic-word overlap), not proof of meaning.
- **Context-aware ambiguity** (`services/ambiguity.py`): "modern" in a store asks about visual style and reference
  stores; "ASAP" asks for a date and milestones; "fast" means latency for an API but delivery speed in "complete it fast".
  No extra LLM call.
- **Relevant missing information** (`services/checklists.py`): per-type checklists (website, e-commerce, mobile,
  API/backend, web app, general software, design). Core items always apply; others only when the request's wording
  makes them relevant. A vague mention ("payment integration") does not close "which gateway".
- **Contradictions** (`services/contradictions.py`): one-page vs several pages, no-login vs login, Android-only vs iOS.
  Both statements are kept, the item is Unclear, a high-priority question is asked, the brief shows a Conflicts block.
  The model's own contradiction flags are kept as well.
- **Questions** are de-duplicated and merged by topic (for example deadline and milestones become one question).
- **Client message generator:** deterministic template built from the questions, editable, copy only. Nothing is sent.
- **UI:** analysis summary, evidence viewer (click a quote to highlight and scroll to it, "Match 2 of 3" for repeats),
  reasons and verification badges, editable brief (editing never changes evidence or statuses), duplicate-submit guard.

## Evaluation
`cd backend && python -m eval.run_eval` runs 30 hand-labelled requests (complete, incomplete, vague, contradictory,
short, prompt-injection, repeated-phrase, Tamil/Hindi/emoji/CRLF). **Scripted mode** feeds the pipeline an answer derived
from the labels plus deliberate defects (invented quote, dropped item, weakly supported item). It measures the
deterministic layers only, **not model accuracy**. With a real key, `python -m eval.run_eval --live` measures the
model on the same set; the last run is written to `backend/eval/last_run_*.json`. Metric definitions are in the file header.

## Security and privacy
- API keys live only in backend environment variables. `.env` is git-ignored. The frontend never sees a key.
- Request text is untrusted: it is wrapped in a per-request random delimiter and the model is told to treat it as data.
  This reduces prompt-injection risk but **does not eliminate it**: for example, an injected instruction that is quoted
  verbatim can still be extracted as a requirement, so a human must review the output.
- Strict CORS, body-size cap, per-IP minute/day rate limits, and no client text in logs (method, path, status, length, latency only).
- No database, no disk writes. **Before sending real client data, review your LLM provider's data-retention and training
  policy and use a plan or setting that does not retain or train on API data.** The text is sent to that provider.
- Generated briefs and messages are never sent anywhere automatically.

## Known limitations
- A quote must match the original under normalisation (case, quote style, dashes, whitespace). Differences in
  accent composition (precomposed vs decomposed) make a quote fail verification and be demoted: the safe direction.
- Highlights use the first occurrence of a repeated quote and are flagged "Multiple matches".
- The semantic-support check and contradiction rules are heuristics. Only three contradiction patterns are detected
  deterministically; subtler ones rely on the model flagging them.
- Checklists add roughly 8-13 "missing" items per request (core items always apply). They are relevant-by-type, not
  tailored to every project, so expect to delete some.
- Adaption AI's JSON-schema support is unverified; use `LLM_STRUCTURED_OUTPUT=json_object` or `none` and test with your key.

## Reliability upgrade (Round 2+)
See [Engineering report](docs/ENGINEERING_REPORT.md) and [Local judging demo](docs/DEMO.md) for changes, measured results, limitations and release checklist. This sanitized distribution intentionally has no real .env, virtual environment or node_modules, and has not been deployed.

### Windows local setup
In one PowerShell terminal:
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env with a fresh provider credential; load variables in the terminal or use --env-file
.\.venv\Scripts\python -m uvicorn app.main:app --env-file .env --port 8000
```
In a second terminal:
```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```
Run backend tests with `.\.venv\Scripts\python -m pytest` from backend. Run `npm test`, `npm run test:provenance` and `npm run build` from frontend. The original provider instructions still apply; do not reuse any exposed key.

### Evaluation
`python -m eval.run_eval` writes `eval/last_run_scripted_v2.json`. The baseline re-scored with the v2 method is in `eval/baseline_scripted_v2.json`. Historical JSON files are preserved, but their scoring is not directly comparable. Use `--live` only with a configured provider and explicit permission to spend API credits.

The new semantic layer is intentionally conservative: it rejects likely unsupported or qualified commitments but is not a natural-language-inference model. Install `regex` for precise Unicode grapheme offsets; the fallback suppresses uncertain highlight positions.

## Competitive upgrade

See [docs/COMPETITIVE_UPGRADE.md](docs/COMPETITIVE_UPGRADE.md) for the exact implemented scope, local verification instructions, reproducible benchmark, and remaining limitations. The optional local NLI adapter is disabled by default; no external API credits are needed for the scripted tests. Deployment is not performed.

## Latest local quality release

Read [docs/FINAL_LOCAL_RELEASE.md](docs/FINAL_LOCAL_RELEASE.md) for changes, measured results, reproducible diagnostics, the local release gate and honest limitations. Earlier engineering documents are historical snapshots. No deployment or paid API usage was performed.

## Excellence release (latest)

Read [docs/EXCELLENCE_RELEASE.md](docs/EXCELLENCE_RELEASE.md) and [docs/VALIDATION_PROTOCOL.md](docs/VALIDATION_PROTOCOL.md). Earlier reports are historical. This release adds a searchable traceability matrix, verification-check trace, per-change review decisions, a frozen synthetic diagnostic and ablation, and a tested jsdom/ASGI workflow harness. No deployment or paid provider calls were performed.

## Championship Edition

See [current engineering release](docs/CHAMPIONSHIP_RELEASE.md), [generated evidence](docs/CHAMPIONSHIP_EVIDENCE.md), and [local API schema](docs/API_SCHEMA.json). The current release records omitted local clauses and bounds rate-limiter capacity. Historical reports remain for comparison. No deployment performed.
