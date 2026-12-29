"""Score the rule engine against independently written labels.

Usage (from backend/):  python -m eval.multilingual.run [cases.json] [--failures] [--ai]

--ai uses the provider configured in .env. It sends the case messages to it and costs API credit.
"""
import asyncio
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

from app.schemas.workspace import RegisterItem
from app.services.reconcile import reconcile


def score(cases, propose=reconcile):
    rows = []
    for case in cases:
        register = [RegisterItem(key=b["id"], title=b["title"], status="CONFIRMED", quotes=[b["title"]]) for b in case["baseline"]]
        proposals = propose(register, case["message"])
        want = case["expected"]
        # One case expects one change: use the proposal that matches it best.
        got = max(proposals, key=lambda p: (p["type"] == want["type"], p["target_key"] == want["target"]), default=None)
        rows.append({
            "case": case,
            "type_ok": bool(got) and got["type"] == want["type"],
            "target_ok": bool(got) and got["target_key"] == want["target"],
            "uncertain": bool(got) and got["confidence"] == "uncertain",
            "got": got,
        })
    return rows


def load_env(path):
    """The app is started with its environment already set; this script reads .env itself."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def ai_proposer(strict=False):
    """Same path as the app: rules first, then the configured model, with the same validation."""
    from app.config import get_settings
    from app.llm.factory import get_llm_provider
    from app.services.workspace_ai import ai_changes

    load_env(Path(__file__).resolve().parents[2] / ".env")
    settings = get_settings()
    llm = get_llm_provider()()

    def propose(register, message):
        rules = reconcile(register, message)
        try:
            return asyncio.run(ai_changes(llm, message, register, rules, settings))
        except Exception as exc:  # one failed call must not lose the rest of the run
            if strict:
                raise
            print(f"AI call failed ({type(exc).__name__}); counted as no answer", file=sys.stderr)
            return []

    return propose


def ratio(n, d):
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "n/a"


def report(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["case"]["language"]].append(r)
    groups["ALL"] = rows
    for name, g in groups.items():
        unsure = [r for r in g if r["case"]["expected"]["uncertain"]]
        sure = [r for r in g if not r["case"]["expected"]["uncertain"]]
        conflicts = [r for r in g if r["case"]["expected"]["type"] == "contradiction"]
        print(f"{name}")
        print(f"  classification accuracy : {ratio(sum(r['type_ok'] for r in g), len(g))}")
        print(f"  target requirement      : {ratio(sum(r['target_ok'] for r in g), len(g))}")
        print(f"  false confirmations     : {ratio(sum(not r['uncertain'] for r in unsure), len(unsure))}  (ambiguous, reported clear)")
        print(f"  false downgrades        : {ratio(sum(r['uncertain'] for r in sure), len(sure))}  (clear, reported uncertain)")
        print(f"  ambiguity detection     : {ratio(sum(r['uncertain'] for r in unsure), len(unsure))}")
        print(f"  conflict detection      : {ratio(sum(r['type_ok'] for r in conflicts), len(conflicts))}")
        caught = sum(r["type_ok"] for r in conflicts)
        raised = sum((r["got"] or {}).get("type") == "contradiction" for r in g)
        flagged = sum(r["uncertain"] for r in g)
        print(f"  conflict precision      : {ratio(caught, raised)}")
        print(f"  ambiguity precision     : {ratio(sum(r['uncertain'] for r in unsure), flagged)}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = Path(args[0]) if args else Path(__file__).with_name("cases.json")
    rows = score(json.loads(path.read_text(encoding="utf-8")), ai_proposer() if "--ai" in sys.argv else reconcile)
    report(rows)
    if "--failures" in sys.argv:
        for r in rows:
            want, got = r["case"]["expected"], r["got"] or {}
            if not (r["type_ok"] and r["target_ok"] and r["uncertain"] == want["uncertain"]):
                print(r["case"]["id"], r["case"]["message"], "| want", want["type"], want["target"], want["uncertain"], "| got", got.get("type"), got.get("target_key"), r["uncertain"])
