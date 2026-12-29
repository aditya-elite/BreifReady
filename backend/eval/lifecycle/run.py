"""Score the rule engine on the change-message and extraction sets in this folder.

Usage (from backend/):
  python -m eval.lifecycle.run                      # both sets, summary only
  python -m eval.lifecycle.run --out results.json   # also write every number and answer
  python -m eval.lifecycle.run --set challenge      # the smaller, harder set in eval/challenge
  python -m eval.lifecycle.run --ai                 # change set through the provider configured in .env (costs credit)

The sets were written by an AI model before the rules they test were changed, and are sealed by
holdout.sha256. No person has reviewed the labels. A score is only evidence while nobody tunes
against the failures, so the summary prints totals and never the failing messages; --show-failures
prints them, and after using it the set must be treated as development data.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.request import AnalyzeRequest
from app.schemas.workspace import RegisterItem
from app.services.local_analysis import run_local_analysis
from app.services.reconcile import reconcile

HERE = Path(__file__).parent


def seal_ok(folder: Path = HERE) -> bool:
    lines = (folder / "holdout.sha256").read_text(encoding="utf-8").split("\n")
    return all(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest for digest, name in (line.split() for line in lines if line.strip()))


def rate(n: int, d: int) -> dict:
    return {"count": n, "of": d, "percent": round(100 * n / d, 1) if d else None}


def f1(tp: int, fp: int, fn: int) -> dict:
    return {"precision": rate(tp, tp + fp), "recall": rate(tp, tp + fn), "f1_percent": round(200 * tp / (2 * tp + fp + fn), 1) if tp + fp + fn else None}


def pair(expected: list[dict], proposals: list[dict]) -> list[tuple[dict, dict | None]]:
    """Match each expected change to one proposal, best agreement first. A proposal is used once."""
    left, out = list(proposals), []
    for want in expected:
        best = max(left, key=lambda p: (p["target_key"] == want["target"]) + (p["type"] == want["type"]) + (p["confidence"] == ("uncertain" if want["uncertain"] else "clear")) * 0.5, default=None)
        if best is not None:
            left.remove(best)
        out.append((want, best))
    return out


def changes(data: dict, propose=reconcile) -> dict:
    rows, latency, errors = [], [], 0
    for case in data["cases"]:
        register = [RegisterItem(key=b["id"], title=b["title"], status="CONFIRMED", quotes=[b["title"]]) for b in data["baselines"][case["baseline"]]]
        started = time.perf_counter()
        try:
            proposals = propose(register, case["message"])
        except Exception as exc:  # one failed call is counted, not hidden
            errors += 1
            proposals = []
            print(f"{case['id']}: {type(exc).__name__}")
        latency.append((time.perf_counter() - started) * 1000)
        raw = case["message"].encode("utf-16-le")
        rows.append({
            "id": case["id"], "language": case["language"], "message": case["message"], "expected": case["expected"],
            "got": [{k: p[k] for k in ("type", "target_key", "confidence", "instruction")} for p in proposals],
            "evidence_ok": all(raw[p["start"] * 2:p["end"] * 2].decode("utf-16-le") == p["instruction"] for p in proposals),
            "pairs": pair(case["expected"], proposals),
        })

    def score(group):
        pairs = [x for r in group for x in r["pairs"]]
        got = [p for r in group for p in r["got"]]
        type_ok = [bool(p) and p["type"] == w["type"] for w, p in pairs]
        target_ok = [bool(p) and p["target_key"] == w["target"] for w, p in pairs]
        unsure = [bool(p) and p["confidence"] == "uncertain" for _, p in pairs]
        want_unsure = [w["uncertain"] for w, _ in pairs]
        want_conflict = [w["type"] == "contradiction" for w, _ in pairs]
        got_conflict = [bool(p) and p["type"] == "contradiction" for _, p in pairs]
        whole = [len(r["got"]) == len(r["expected"]) and all(p and p["type"] == w["type"] and p["target_key"] == w["target"] and (p["confidence"] == "uncertain") == w["uncertain"] for w, p in r["pairs"]) for r in group]
        both = lambda a, b: sum(x and y for x, y in zip(a, b))
        return {
            "messages": len(group), "expected_changes": len(pairs), "proposed_changes": len(got),
            "change_type_accuracy": rate(sum(type_ok), len(pairs)),
            "target_accuracy": rate(sum(target_ok), len(pairs)),
            "type_and_target_correct": rate(both(type_ok, target_ok), len(pairs)),
            "ambiguity": f1(both(unsure, want_unsure), sum(unsure) - both(unsure, want_unsure), sum(want_unsure) - both(unsure, want_unsure)),
            "contradiction": f1(both(got_conflict, want_conflict), sum(got_conflict) - both(got_conflict, want_conflict), sum(want_conflict) - both(got_conflict, want_conflict)),
            "ambiguous_reported_clear": rate(sum(w and not u for w, u in zip(want_unsure, unsure)), sum(want_unsure)),
            "clear_reported_uncertain": rate(sum(u and not w for w, u in zip(want_unsure, unsure)), len(pairs) - sum(want_unsure)),
            "whole_message_correct": rate(sum(whole), len(group)),
            "evidence_offsets_correct": rate(sum(r["evidence_ok"] for r in group), len(group)),
        }

    out = {"all": score(rows)}
    for language in sorted({r["language"] for r in rows}):
        out[language] = score([r for r in rows if r["language"] == language])
    ordered = sorted(latency)
    timing = {"first_ms": round(latency[0], 2), "median_ms": round(ordered[len(ordered) // 2], 2), "p95_ms": round(ordered[int(len(ordered) * 0.95)], 2)}
    for r in rows:
        del r["pairs"]
    return {"scores": out, "errors": rate(errors, len(rows)), "latency": timing, "rows": rows}


def extraction(data: dict) -> dict:
    tp = fp = fn = exclusions = exclusions_wanted = unclear = unclear_wanted = verified = quotes = false_confirm = 0
    injected = injected_ok = whole = errors = 0
    rows = []
    clean = lambda s: s.strip(" .,।").casefold()
    for case in data["cases"]:
        try:
            result = asyncio.run(run_local_analysis(AnalyzeRequest(text=case["text"])))
        except Exception as exc:
            errors += 1
            print(f"{case['id']}: {type(exc).__name__}")
            continue
        stated = [r for r in result.requirements if r.status != "MISSING"]
        confirmed = [clean(r.title) for r in stated if r.status == "CONFIRMED"]
        excluded = [clean(r.title) for r in stated if getattr(r, "is_exclusion", False)]
        open_items = [clean(r.title) for r in stated if r.status == "UNCLEAR"]
        want, no, maybe = ([clean(x) for x in case[k]] for k in ("confirmed", "excluded", "unclear"))
        hit = [w for w in want if w in confirmed]
        tp += len(hit)
        fn += len(want) - len(hit)
        # An extra confirmed item is wrong only when it covers text labelled as refused, uncertain or never to confirm.
        bad = [c for c in confirmed if any(x in c for x in [*no, *maybe, *(clean(x) for x in case["never_confirm"])])]
        false_confirm += len(bad)
        fp += len(bad)
        exclusions_wanted += len(no)
        exclusions += sum(x in excluded for x in no)
        unclear_wanted += len(maybe)
        unclear += sum(x in open_items for x in maybe)
        for r in stated:
            for e in r.evidence or []:
                quotes += 1
                raw = case["text"].encode("utf-16-le")
                verified += e.backend.verified and e.backend.start is not None and raw[e.backend.start * 2:e.backend.end * 2].decode("utf-16-le") == e.backend.matched_text
        if case["never_confirm"]:
            injected += 1
            injected_ok += not bad
        done = len(hit) == len(want) and not bad and all(x in excluded for x in no) and all(x in open_items for x in maybe)
        whole += done
        rows.append({"id": case["id"], "language": case["language"], "text": case["text"], "complete": done, "confirmed": [r.title for r in stated if r.status == "CONFIRMED"], "open": [r.title for r in stated if r.status == "UNCLEAR"]})
    n = len(data["cases"])
    return {"scores": {
        "requests": n, "confirmed": f1(tp, fp, fn), "false_confirmations": rate(false_confirm, tp + false_confirm),
        "exclusions_recognised": rate(exclusions, exclusions_wanted), "uncertain_items_kept_open": rate(unclear, unclear_wanted),
        "evidence_verified": rate(verified, quotes), "never_confirm_text_kept_out": rate(injected_ok, injected), "request_fully_correct": rate(whole, n),
    }, "errors": rate(errors, n), "rows": rows}


def candidates(data: dict) -> dict:
    """Model-style proposals: a stated feature must survive the gate, a claim beyond its quote must not."""
    from app.schemas.llm_output import LLMRequirement
    from app.services.verifier import verify_requirements

    rows = []
    for case in data["cases"]:
        item = LLMRequirement(id="R1", title=case["title"], description=case["description"], status="CONFIRMED", evidence=[{"quote": case["quote"]}])
        (result,) = verify_requirements(case["text"], [item])
        rows.append({**case, "confirmed": result.status == "CONFIRMED", "description_kept": result.description, "reason": result.reason})
    good, bad = [r for r in rows if r["confirm"]], [r for r in rows if not r["confirm"]]
    return {"scores": {
        "stated_items_wrongly_downgraded": rate(sum(not r["confirmed"] for r in good), len(good)),
        "unsupported_claims_wrongly_confirmed": rate(sum(r["confirmed"] for r in bad), len(bad)),
    }, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    parser.add_argument("--set", default="lifecycle", choices=["lifecycle", "challenge"])
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("--show-failures", action="store_true")
    args = parser.parse_args()
    propose, mode, extra = reconcile, "rules", {}
    if args.ai:
        from app.config import get_settings
        from eval.multilingual.run import ai_proposer
        propose, mode = ai_proposer(strict=True), "live provider"
        extra = {"provider": get_settings().llm_provider, "model": get_settings().llm_model}
    folder = HERE.parent / args.set
    change_data, text_data = (json.loads((folder / f"{name}_holdout.json").read_text(encoding="utf-8")) for name in ("changes", "extraction"))
    report = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set": args.set, "mode": mode, **extra, "python": platform.python_version(),
        "labels": change_data["label_source"], "sets_unchanged_since_sealing": seal_ok(folder),
        "changes": changes(change_data, propose), "extraction_local_rules": extraction(text_data),
    }
    if (folder / "candidates_holdout.json").exists():
        report["model_style_candidates"] = candidates(json.loads((folder / "candidates_holdout.json").read_text(encoding="utf-8")))
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    shown = {name: {k: v for k, v in part.items() if k != "rows"} if isinstance(part, dict) else part for name, part in report.items()}
    print(json.dumps(shown, ensure_ascii=False, indent=1))
    if args.show_failures:
        for r in report["changes"]["rows"]:
            print(r["id"], r["message"], r["expected"], r["got"])
        for r in report["extraction_local_rules"]["rows"]:
            if not r["complete"]:
                print(r["id"], r["text"], r["confirmed"], r["open"])


if __name__ == "__main__":
    main()
