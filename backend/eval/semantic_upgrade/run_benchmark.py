"""Benchmark runner for the structured semantic verification upgrade.

Computes Phase 6 metrics on separate development and frozen validation sets, plus
contradiction detection precision and recall.

NOTE: Cases in dev_cases.json and validation_heldout.json were authored by the implementing
engineer for deterministic regression testing. They do NOT estimate independent human-labelled
or real-model accuracy.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.schemas.common import Status  # noqa: E402
from app.schemas.llm_output import LLMEvidence, LLMRequirement  # noqa: E402
from app.services.contradictions import detect_conflicts  # noqa: E402
from app.services.verifier import verify_requirements  # noqa: E402

REF = date(2026, 12, 23)
CONFLICT_CASES = [
    ("Deliver by 25/12/2026. Deadline is 2026-12-30.", True, "deadline"),
    ("Deliver within 1 week. Deadline is within 3 weeks.", True, "deadline"),
    ("Budget is ₹5000. Budget is ₹15000.", True, "budget"),
    ("No login required. Users must have login.", True, "login"),
    ("One-page website with five pages.", True, "pages"),
    ("Android only app that also ships to iOS.", True, "platform"),
    ("Deliver by 25/12/2026. Due on 25 December 2026.", False, None),
    ("Deliver within 2 weeks. Complete within 14 days.", False, None),
    ("Deliver by 25/12/2026. Meeting on 2026-12-30.", False, None),
    ("Prototype due 2026-12-10. Final delivery due 2026-12-30.", False, None),
    ("Deliver by 25/12/2026. Revised deadline is 2027-01-10.", False, None),
    ("Budget is ₹5000. Updated budget is ₹15000.", False, None),
]


def _div(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def score_cases(cases: list[dict]) -> dict:
    tp = fp = tn = fn = 0
    verified_quotes = 0
    failures = []
    for c in cases:
        req = verify_requirements(
            c["source"],
            [LLMRequirement(id="R1", title=c["claim"], status="CONFIRMED", evidence=[LLMEvidence(quote=c["quote"])])],
            reference_date=REF,
        )[0]
        pred = req.status == Status.CONFIRMED
        if any(e.backend.verified for e in (req.evidence or [])):
            verified_quotes += 1
        exp = c["expected"]
        if pred and exp:
            tp += 1
        elif pred and not exp:
            fp += 1
            failures.append({"id": c["id"], "type": "false_confirmation", "reason": req.reason})
        elif not pred and not exp:
            tn += 1
        else:
            fn += 1
            failures.append({"id": c["id"], "type": "false_downgrade", "reason": req.reason})
    return {
        "total": len(cases),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": _div(tp + tn, len(cases)),
        "confirmed_precision": _div(tp, tp + fp),
        "confirmed_recall": _div(tp, tp + fn),
        "false_confirmation_rate": _div(fp, tp + fp),
        "false_downgrade_rate": _div(fn, tp + fn),
        "verified_evidence_coverage": _div(verified_quotes, len(cases)),
        "failures": failures,
    }


def score_conflicts() -> dict:
    tp = fp = tn = fn = 0
    for text, has_conflict, key in CONFLICT_CASES:
        found = {c.key for c in detect_conflicts(text)}
        pred = (key in found) if key else bool(found)
        if pred and has_conflict:
            tp += 1
        elif pred and not has_conflict:
            fp += 1
        elif not pred and not has_conflict:
            tn += 1
        else:
            fn += 1
    return {
        "total": len(CONFLICT_CASES),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": _div(tp, tp + fp),
        "recall": _div(tp, tp + fn),
    }


def main() -> None:
    here = Path(__file__).parent
    dev = json.loads((here / "dev_cases.json").read_text(encoding="utf-8"))
    val_path = here / "validation_heldout.json"
    sha_path = here / "validation_heldout.sha256"
    digest = hashlib.sha256(val_path.read_bytes()).hexdigest()
    if sha_path.exists():
        assert digest == sha_path.read_text(encoding="utf-8").strip(), "Frozen validation set modified!"
    else:
        sha_path.write_text(digest + "\n", encoding="utf-8")
    val = json.loads(val_path.read_text(encoding="utf-8"))
    out = {
        "mode": "deterministic structured-evidence benchmark (NOT independent human or live-model accuracy)",
        "reference_date": REF.isoformat(),
        "validation_sha256": digest,
        "dev": score_cases(dev),
        "validation": score_cases(val),
        "conflicts": score_conflicts(),
    }
    print(json.dumps(out, indent=2))
    (here / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
