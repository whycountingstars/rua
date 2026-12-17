import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path


def iou(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union if union > 0 else 0.0


def select(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["confidence"] >= 0.1 and row.get("parent_bbox_xyxy"):
            groups[(row["image_id"], row["category"])].append(row)
    selected = []
    for candidates in groups.values():
        candidates.sort(
            key=lambda row: row["confidence"] * row.get("parent_confidence", 1), reverse=True
        )
        kept = []
        for row in candidates:
            if all(iou(row["parent_bbox_xyxy"], k["parent_bbox_xyxy"]) < 0.5 for k in kept):
                kept.append(row)
        selected.extend(kept)
    return selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--attempts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    raw = args.predictions.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line]
    selected = select(rows)
    (args.out / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in selected), encoding="utf-8"
    )
    (args.out / "attempts.jsonl").write_bytes(args.attempts.read_bytes())
    (args.out / "source.py").write_bytes(Path(__file__).read_bytes())
    plan = {
        "rule": "descending part_confidence * parent_confidence; parent-box NMS IoU 0.5",
        "threshold": 0.1,
        "annotation_access": False,
        "missing_parent_policy": "reject prediction; retain every original evaluation target",
        "input_predictions_sha256": hashlib.sha256(raw).hexdigest(),
        "input_attempts_sha256": hashlib.sha256(args.attempts.read_bytes()).hexdigest(),
        "input_count": len(rows),
        "output_count": len(selected),
        "latency": "attempts preserve detector times; candidate-selection overhead not measured",
        "interpretation": "one point per predicted object group, not oracle target identity",
    }
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps(plan))


if __name__ == "__main__":
    main()
