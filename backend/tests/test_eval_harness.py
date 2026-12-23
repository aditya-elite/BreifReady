"""Regression guard for the evaluation harness (scripted mode). These thresholds protect the deterministic
layers; they say nothing about the accuracy of a real model."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout

from eval.cases import CASES
from eval.run_eval import main


def test_dataset_is_20_to_30_cases_and_covers_every_required_kind():
    assert 20 <= len(CASES) <= 30
    tags = {t for c in CASES for t in c["tags"]}
    assert {"complete", "incomplete", "vague", "contradiction", "short", "injection", "repeated", "unicode"} <= tags
    assert len({c["id"] for c in CASES}) == len(CASES)


async def test_scripted_run_has_no_pipeline_errors_and_sane_floors(monkeypatch):
    monkeypatch.setattr("eval.run_eval.CASES", CASES[:26])  # Preserve the original 3/3 baseline.
    monkeypatch.setattr("sys.argv", ["run_eval"])
    buf = io.StringIO()
    with redirect_stdout(buf):
        await main()
    metrics = json.loads(buf.getvalue()[buf.getvalue().index("{\n"):])
    assert metrics["pipeline_errors"] == 0
    assert metrics["exact_quote_validity_pct"] >= 90
    assert metrics["requirement_recall_pct"] >= 90
    assert metrics["contradictions_detected"] == "3/3"
    assert metrics["false_confirmed_rate_pct"] <= 5
