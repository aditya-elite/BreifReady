"""Test doubles: a scripted fake LLM and a helper to build raw model answers."""
from __future__ import annotations

import asyncio
from typing import Any

from app.llm.base import LLMClient


class FakeLLM(LLMClient):
    """Returns scripted replies in order. A reply may be a dict (returned), or an Exception
    instance (raised). The last reply repeats if more calls are made."""

    def __init__(self, *replies: Any, delay_s: float = 0.0) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.delay_s = delay_s

    async def analyze(self, system_prompt, user_prompt, json_schema, timeout_s):
        self.calls.append(
            {"system": system_prompt, "user": user_prompt, "schema": json_schema, "timeout_s": timeout_s}
        )
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        reply = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return reply


def req(id, title, status="CONFIRMED", quotes=(), **kw):
    data: dict[str, Any] = {"id": id, "title": title, "status": status}
    if status != "MISSING":
        data["evidence"] = [{"quote": q} for q in quotes]
    data.update(kw)
    return data


def answer(requirements, project_type="website_with_login", **kw) -> dict:
    data = {
        "project_type": project_type,
        "prompt_injection_detected": False,
        "notice": None,
        "requirements": requirements,
        "questions": [],
        "deliverables": [],
    }
    data.update(kw)
    return data


def good_sample_answer() -> dict:
    return answer(
        [
            req("R1", "Website development", quotes=["Build a modern website"]),
            req("R2", "Login functionality", quotes=["login functionality"]),
            req("R3", "Admin dashboard", quotes=["admin dashboard"]),
            req("R4", "Visual design", "UNCLEAR", ["modern"], vague_term="modern",
                clarification_needed="Style, reference sites and colours"),
            req("R5", "Delivery deadline", "UNCLEAR", ["ASAP"], vague_term="ASAP",
                clarification_needed="Exact date and milestones", checklist_key="deadline"),
            req("R6", "Number of pages", "MISSING", why_relevant="Affects scope", checklist_key="pages"),
        ],
        questions=[
            {"id": "Q1", "text": "What exact date do you need this by?", "priority": "HIGH", "requirement_ids": ["R5"]},
        ],
        deliverables=[
            {"item": "Website build", "requirement_id": "R1", "tag": "confirmed"},
            {"item": "Hosting setup", "requirement_id": None, "tag": "suggested"},
        ],
    )
