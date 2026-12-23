"""Evaluation harness.

    python -m eval.run_eval              # scripted mode: deterministic layers only (no network)
    python -m eval.run_eval --live       # real model via LLM_* env vars (needs an API key)

SCRIPTED MODE DOES NOT MEASURE MODEL ACCURACY. The "model answer" is derived from the hand labels, with
the deliberate defects listed in cases.py injected. It checks how the verifier, semantic check,
ambiguity rules, contradiction net, checklist and brief logic react. Only --live numbers say anything
about a real model, and only for this small, hand-labelled set.

Metric definitions (micro-averaged over all cases):
  requirement precision / recall: CONFIRMED+UNCLEAR requirements in the final response vs gold items,
      matched using exact normalized titles or explicit gold aliases (not quote overlap).
  classification accuracy: among matched items, same status (CONFIRMED vs UNCLEAR).
  exact-quote validity: model quotes found verbatim in the request / all model quotes.
  heuristic semantic pass: raw CONFIRMED items with verified quotes passing the heuristic / those items; NOT human entailment accuracy.
  missing-item relevance: checklist MISSING items not labelled irrelevant / all checklist MISSING items.
  expected-missing recall: labelled expected MISSING keys that were reported.
  irrelevant requirement rate: final requirements matching no gold item / all final requirements.
  false-confirmed rate: final CONFIRMED items unmatched OR matched to a non-confirmed gold item / all final CONFIRMED items.
"""
from __future__ import annotations

import argparse
import time
import math
import statistics
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings, get_settings  # noqa: E402
from app.llm.base import LLMClient  # noqa: E402
from app.schemas.common import ProjectType  # noqa: E402
from app.schemas.request import AnalyzeRequest  # noqa: E402
from app.services.checklists import CHECKLISTS  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402
from app.services.semantics import check_semantic_support  # noqa: E402
from app.services.verifier import locate  # noqa: E402
from eval.cases import CASES, C, U  # noqa: E402

TITLE_TO_KEY = {e.item.title: e.item.key for es in CHECKLISTS.values() for e in es}


def scripted_answer(case: dict) -> dict:
    items = [dict(x) for x in (case.get("model_reqs") or case["gold"])]
    for d in case.get("defects", []):
        if "drop" in d:
            items = [x for x in items if x["title"] != d["drop"]]
        if "bad_quote" in d:
            for x in items:
                if x["title"] == d["bad_quote"]:
                    x["quote"] = "this paraphrase is not in the request"
        if "misclassify" in d:
            title, status = d["misclassify"]
            for x in items:
                if x["title"] == title:
                    x["status"] = status
        if "extra" in d:
            status, title, quote = d["extra"]
            items.append({"status": status, "title": title, "quote": quote})
    reqs = []
    for i, x in enumerate(items, start=1):
        r = {"id": f"R{i}", "title": x["title"], "status": x["status"],
             "evidence": [{"quote": x["quote"]}], "checklist_key": x.get("key")}
        if x["status"] == U:
            r["vague_term"] = x.get("vague_term")
            r["clarification_needed"] = "Please clarify"
            r["is_contradiction"] = bool(x.get("contradiction"))
        reqs.append(r)
    return {
        "project_type": case["type"],
        "prompt_injection_detected": bool(case.get("injection")),
        "notice": "No project requirements were found." if case.get("none") else None,
        "requirements": reqs, "questions": [], "deliverables": [],
    }


class Scripted(LLMClient):
    def __init__(self, answer): self.answer = answer
    async def analyze(self, system_prompt, user_prompt, json_schema, timeout_s): return self.answer


class Recording(LLMClient):
    """Wraps a real client and remembers the raw answer so quote validity can be measured."""
    def __init__(self, inner): self.inner, self.last = inner, None
    async def analyze(self, *a, **k):
        self.last = await self.inner.analyze(*a, **k)
        return self.last


def _norm(s): return " ".join(s.lower().split())


def matches(gold_title: str, pred_title: str) -> bool:
    a, b = _norm(gold_title), _norm(pred_title)
    return a == b


def same_item(gold: dict, pred) -> bool:
    """Strict label match plus explicit aliases; shared evidence alone is not equivalence.
    This conservative proxy undercounts valid paraphrases; adjudicate separately by humans.
    """
    return any(matches(label, pred.title) for label in [gold["title"], *gold.get("aliases", [])])


def _tokens(s): return {w for w in _norm(s).replace("-", " ").split() if len(w) > 2}


def missing_covers(key: str, missing_titles: list[str]) -> bool:
    """True if some MISSING requirement is (a rewording of) the checklist item `key`."""
    item = next((e.item for es in CHECKLISTS.values() for e in es if e.item.key == key), None)
    if item is None:
        return False
    want = _tokens(item.title) | _tokens(item.topic or "")
    for t in missing_titles:
        got = _tokens(t)
        if t == item.title or (want and got and len(want & got) / min(len(want), len(got)) >= 0.5):
            return True
    return False


async def run_case(case, llm_factory, settings):
    raw_holder = Scripted(scripted_answer(case)) if llm_factory is None else Recording(llm_factory())
    started = time.perf_counter()
    try:
        resp = await run_pipeline(AnalyzeRequest(text=case["text"], project_type_override=ProjectType(case["type"]) if llm_factory is None else None), raw_holder, settings)
    except Exception as exc:  # report, never hide
        return {"id": case["id"], "error": getattr(exc, "code", None) or type(exc).__name__}
    raw = raw_holder.answer if llm_factory is None else raw_holder.last
    return {"id": case["id"], "resp": resp, "raw": raw, "elapsed_ms": (time.perf_counter()-started)*1000}


def score(case, out, agg):
    resp, raw = out["resp"], out["raw"]
    text = case["text"]
    agg["project_type_correct"] += resp.project_type.value == case["type"]
    had_gold_conflict = any(x.get("contradiction") for x in case["gold"])
    agg["negative_conflict_cases"] += not had_gold_conflict
    agg["false_conflict_cases"] += not had_gold_conflict and any(x.is_contradiction for x in resp.requirements)
    raw_confirmed = [r for r in raw.get("requirements", []) if r.get("status") == C]
    agg["raw_confirmed"] += len(raw_confirmed)
    agg["raw_false_confirmed"] += sum(not any(g["status"] == C and matches(g["title"], r.get("title", "")) for g in case["gold"]) for r in raw_confirmed)
    pred = [r for r in resp.requirements if r.status.value in (C, U)]
    gold = case["gold"]
    used, tp, status_ok = set(), 0, 0
    matched_status = {}
    for gi in gold:
        for pi, p in enumerate(pred):
            if pi not in used and same_item(gi, p):
                used.add(pi); tp += 1; matched_status[pi] = gi["status"]
                status_ok += p.status.value == gi["status"]
                break
    agg["pred"] += len(pred); agg["gold"] += len(gold); agg["tp"] += tp; agg["status_ok"] += status_ok
    pc = [p for p in pred if p.status.value == C]
    unmatched = [pi for pi in range(len(pred)) if pi not in used]
    agg["unmatched"] += len(unmatched)
    agg["pred_conf"] += len(pc)
    agg["false_conf"] += sum(1 for pi, p in enumerate(pred) if p.status.value == C and matched_status.get(pi) != C)

    for r in raw.get("requirements", []):
        for ev in r.get("evidence") or []:
            agg["quotes"] += 1
            agg["quotes_ok"] += locate(text, ev["quote"]).exists
        if r["status"] == C:
            ok_quotes = [e["quote"] for e in r.get("evidence") or [] if locate(text, e["quote"]).exists]
            if ok_quotes:
                agg["sem_total"] += 1
                agg["sem_ok"] += check_semantic_support(r["title"], r.get("description"), ok_quotes).value == "supported"

    missing_titles = [r.title for r in resp.requirements if r.status.value == "MISSING"]
    missing = [TITLE_TO_KEY.get(t) or next((k for k in case.get("irrelevant_missing", []) if missing_covers(k, [t])), None) for t in missing_titles]
    agg["missing"] += len(missing)
    agg["missing_irrelevant"] += sum(1 for k in missing if k in case.get("irrelevant_missing", []))
    exp = case.get("expect_missing", [])
    agg["exp_missing"] += len(exp)
    agg["exp_missing_found"] += sum(1 for k in exp if k in missing or missing_covers(k, missing_titles))
    agg["contradictions"] += sum(1 for gi in gold if gi.get("contradiction"))
    agg["contradictions_found"] += sum(1 for gi in gold if gi.get("contradiction") and any(r.is_contradiction and (same_item(gi,r) or _norm(r.title)=={"login":"user login","platforms":"target platforms"}.get(_norm(gi["title"]))) for r in resp.requirements))
    agg["downgraded"] += sum(1 for r in resp.requirements if r.semantic_support.value == "weak")
    agg["demoted"] += sum(1 for r in resp.requirements if r.demoted)
    diag = {
        "false_confirmed": [p.title for pi,p in enumerate(pred) if p.status.value == C and matched_status.get(pi) != C],
        "unmatched_predicted": [f"{pred[pi].status.value}: {pred[pi].title}" for pi in unmatched],
        "unmatched_gold": [gi["title"] for gi in gold if not any(same_item(gi, p) for p in pred)],
        "wrong_status": [gi["title"] for gi in gold for p in pred if same_item(gi, p) and p.status.value != gi["status"]],
        "expected_missing_not_found": [k for k in case.get("expect_missing", []) if not (k in missing or missing_covers(k, missing_titles))],
    }
    agg.setdefault("_details", {})[case["id"]] = diag


def pct(a, b): return None if b == 0 else round(100 * a / b, 1)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    settings = get_settings() if args.live else Settings()
    factory = None
    if args.live:
        from app.llm.factory import create_llm_client
        factory = lambda: create_llm_client(settings)  # noqa: E731
    agg = {k: 0 for k in ("pred", "gold", "tp", "status_ok", "unmatched", "pred_conf", "false_conf", "quotes", "quotes_ok",
                          "sem_total", "sem_ok", "missing", "missing_irrelevant", "exp_missing", "exp_missing_found",
                          "contradictions", "contradictions_found", "downgraded", "demoted", "project_type_correct", "negative_conflict_cases", "false_conflict_cases", "raw_confirmed", "raw_false_confirmed")}
    errors = []
    durations = []
    for case in CASES:
        out = await run_case(case, factory, settings)
        if "error" in out:
            errors.append(out); agg["gold"] += len(case["gold"]); agg["exp_missing"] += len(case.get("expect_missing", [])); agg["contradictions"] += sum(bool(gi.get("contradiction")) for gi in case["gold"]); print(f"{case['id']:32} ERROR {out['error']}"); continue
        score(case, out, agg)
        durations.append(out["elapsed_ms"])
        r = out["resp"]
        print(f"{case['id']:32} conf={sum(x.status.value==C for x in r.requirements)} unclear={sum(x.status.value==U for x in r.requirements)} "
              f"missing={sum(x.status.value=='MISSING' for x in r.requirements)} conflicts={len(r.brief.conflicts)}")
    details = agg.pop("_details", {})
    metrics = {
        "errors": [{"id": e["id"], "error": e["error"]} for e in errors],
        "mode": "live" if args.live else "scripted (deterministic layers only; NOT model accuracy)",
        "cases": len(CASES), "pipeline_errors": len(errors),
        "requirement_precision_pct": pct(agg["tp"], agg["pred"]),
        "requirement_recall_pct": pct(agg["tp"], agg["gold"]),
        "classification_accuracy_pct": pct(agg["status_ok"], agg["tp"]),
        "exact_quote_validity_pct": pct(agg["quotes_ok"], agg["quotes"]),
        "heuristic_semantic_pass_pct": pct(agg["sem_ok"], agg["sem_total"]),
        "pipeline_success_pct": pct(len(CASES)-len(errors),len(CASES)),
        "evaluation_version": "2-strict-label",
        "project_type_accuracy_pct": pct(agg["project_type_correct"], len(CASES)) if args.live else None,
        "false_conflict_case_rate_pct": pct(agg["false_conflict_cases"], agg["negative_conflict_cases"]),
        "raw_extraction_false_confirmed_pct": pct(agg["raw_false_confirmed"], agg["raw_confirmed"]),
        "pipeline_latency_ms": {"median": round(statistics.median(durations),2), "p95": round(sorted(durations)[math.ceil(.95*len(durations))-1],2)} if durations else None,
        "missing_item_relevance_pct": pct(agg["missing"] - agg["missing_irrelevant"], agg["missing"]),
        "expected_missing_recall_pct": pct(agg["exp_missing_found"], agg["exp_missing"]),
        "irrelevant_requirement_rate_pct": pct(agg["unmatched"], agg["pred"]),
        "false_confirmed_rate_pct": pct(agg["false_conf"], agg["pred_conf"]),
        "contradictions_detected": f'{agg["contradictions_found"]}/{agg["contradictions"]}',
        "semantic_downgrades": agg["downgraded"], "quote_demotions": agg["demoted"],
        "counts": agg,
        "details": details,
    }
    print(json.dumps(metrics, indent=2))
    out_path = Path(__file__).parent / ("last_run_live_v2.json" if args.live else "last_run_scripted_v2.json")
    out_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
