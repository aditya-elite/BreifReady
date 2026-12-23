"""The frontend's cached sample must equal what the live pipeline produces, and obey the schema."""
from __future__ import annotations

import json

from app.schemas.response import AnalyzeResponse
from scripts.generate_sample import OUTPUT, SAMPLE_TEXT, build, render


def utf16_slice(text, start, end):
    return text.encode("utf-16-le")[start * 2 : end * 2].decode("utf-16-le")


async def test_committed_sample_matches_live_pipeline_output():
    committed = OUTPUT.read_text(encoding="utf-8")
    assert committed == render(await build()), "run: python -m scripts.generate_sample"


def test_sample_validates_against_the_response_schema_and_offsets_are_exact():
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    resp = AnalyzeResponse.model_validate(data)
    seen = 0
    for r in resp.requirements:
        for e in r.evidence or []:
            b = e.backend
            if b.start is not None:
                seen += 1
                assert utf16_slice(SAMPLE_TEXT, b.start, b.end) == b.matched_text
    assert seen >= 5
    assert all(r.status != "CONFIRMED" or r.title in resp.brief.confirmed_scope for r in resp.requirements)
