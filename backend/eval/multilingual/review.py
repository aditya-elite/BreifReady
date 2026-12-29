"""Let a person check benchmark labels in a spreadsheet.

  python -m eval.multilingual.review export candidate_200.json labels.csv
  python -m eval.multilingual.review import candidate_200.json labels.csv reviewed.json

In the CSV, correct type, target and uncertain where needed and put your name in "reviewer".
Only rows with a reviewer name are written to the reviewed file.
"""
import csv
import json
import sys
from pathlib import Path

TYPES = {"addition", "modification", "removal", "contradiction", "clarification", "unclassified"}
HERE = Path(__file__).parent
FIELDS = ["id", "language", "baseline", "message", "type", "target", "uncertain", "reviewer"]


def export(cases, out):
    # utf-8-sig so spreadsheet programs show Tamil and Hindi correctly.
    with open(out, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        for c in cases:
            want = c["expected"]
            writer.writerow({"id": c["id"], "language": c["language"], "baseline": "; ".join(f"{b['id']} {b['title']}" for b in c["baseline"]),
                             "message": c["message"], "type": want["type"], "target": want["target"] or "", "uncertain": "yes" if want["uncertain"] else "no", "reviewer": ""})


def import_labels(cases, source):
    by_id = {c["id"]: c for c in cases}
    reviewed, changed = [], 0
    with open(source, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("reviewer") or "").strip()
            if not name:
                continue
            case = by_id[row["id"]]
            kind, unsure = row["type"].strip().lower(), row["uncertain"].strip().lower()
            if kind not in TYPES or unsure not in ("yes", "no"):
                raise ValueError(f"{row['id']}: type or uncertain is not a recognised value")
            expected = {"type": kind, "target": row["target"].strip() or None, "uncertain": unsure == "yes"}
            changed += expected != case["expected"]
            reviewed.append({**case, "expected": expected, "label_source": f"checked by {name}"})
    return reviewed, changed


if __name__ == "__main__":
    action, source, sheet, *rest = sys.argv[1:]
    path = Path(source) if Path(source).exists() else HERE / source
    data = json.loads(path.read_text(encoding="utf-8"))
    if action == "export":
        export(data, sheet)
        print(f"{len(data)} rows written to {sheet}")
    else:
        rows, changed = import_labels(data, sheet)
        Path(rest[0]).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(rows)} reviewed rows, {changed} labels changed")
