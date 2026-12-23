"""Regenerate frontend/src/data/sample.json.

The sample is produced by running the REAL pipeline (verifier, checklist reconciliation, brief
builder, response validation) on a scripted model answer, so it matches the live schema and
carries exact UTF-16 offsets. A test fails if the committed file drifts from this output.

    cd backend && python -m scripts.generate_sample
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.schemas.request import AnalyzeRequest  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402
from app.llm.base import LLMClient  # noqa: E402

SAMPLE_TEXT = (
    "Build a modern e-commerce website with login functionality. "
    "Include an admin dashboard and payment integration. Complete it ASAP."
)
OUTPUT = ROOT.parent / "frontend" / "src" / "data" / "sample.json"


def scripted_answer() -> dict:
    """A scripted model answer. Missing items, ambiguity questions and the brief are NOT scripted:
    they come from the real deterministic pipeline."""

    def conf(i, title, quote, key=None):
        return {"id": f"R{i}", "title": title, "status": "CONFIRMED", "evidence": [{"quote": quote}],
                "checklist_key": key}

    return {
        "project_type": "ecommerce",
        "prompt_injection_detected": False,
        "notice": None,
        "requirements": [
            conf(1, "E-commerce website", "Build a modern e-commerce website"),
            conf(2, "Login functionality", "login functionality"),
            conf(3, "Admin dashboard", "admin dashboard"),
            conf(4, "Payment integration", "payment integration"),
            {
                "id": "R5", "title": "Visual design", "status": "UNCLEAR",
                "evidence": [{"quote": "modern"}], "vague_term": "modern",
                "clarification_needed": "Preferred style", "checklist_key": "design_references",
            },
            {
                "id": "R6", "title": "Delivery deadline", "status": "UNCLEAR",
                "evidence": [{"quote": "Complete it ASAP"}], "vague_term": "ASAP",
                "clarification_needed": "Exact delivery date", "checklist_key": "deadline",
            },
        ],
        "questions": [],
        "deliverables": [
            {"item": "E-commerce website build", "requirement_id": "R1", "tag": "confirmed"},
            {"item": "User login (sign-in) feature", "requirement_id": "R2", "tag": "confirmed"},
            {"item": "Admin dashboard", "requirement_id": "R3", "tag": "confirmed"},
            {"item": "Payment integration", "requirement_id": "R4", "tag": "confirmed"},
            {"item": "Hosting and domain setup", "requirement_id": None, "tag": "suggested"},
            {"item": "Handover documentation", "requirement_id": None, "tag": "suggested"},
        ],
    }


class _Scripted(LLMClient):
    async def analyze(self, system_prompt, user_prompt, json_schema, timeout_s):
        return scripted_answer()


async def build() -> dict:
    resp = await run_pipeline(AnalyzeRequest(text=SAMPLE_TEXT), _Scripted(), Settings())
    return json.loads(resp.model_copy(update={"analysis_mode":"scripted_sample"}).model_dump_json())


def render(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(asyncio.run(build())), encoding="utf-8")
    print(f"wrote {OUTPUT}")
