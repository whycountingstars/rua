import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

if __package__:
    from .part_metrics import evaluate, read_jsonl
else:
    from part_metrics import evaluate, read_jsonl

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json"
EXPECTED_SHA = "1aa33e811260edacd55c3d69faf3bacb61656716302de0e4b5c5941f7e07dbdb"
THRESHOLD = 0.1


def negative_summary(cases):
    total = len(cases)
    failures = sum(row["attempt_status"] == "failed" for row in cases)
    alarms = sum(bool(row["detections"]) for row in cases)
    ok = total - failures
    return {
        "explicit_negative_queries": total,
        "failed_queries": failures,
        "false_alarm_queries": alarms,
        "correct_rejections": ok - alarms,
        "false_alarm_rate_on_completed": alarms / ok if ok else None,
        "correct_rejections_per_all": (ok - alarms) / total if total else None,
    }


def score(manifest, predictions, attempts):
    point_only, associated = [], []
    for row in predictions:
        if not row.get("pixel_sha256"):
            raise ValueError("Missing prediction pixel digest")
        has_box = "parent_bbox_xyxy" in row
        if row.get("parent_association", has_box) is not has_box:
            raise ValueError("parent_association and parent bbox disagree")
        if "parent_confidence" in row:
            conf = row["parent_confidence"]
            if (
                not has_box
                or type(conf) not in (int, float)
                or not math.isfinite(conf)
                or not 0 <= conf <= 1
            ):
                raise ValueError("Invalid parent confidence")
        point_only.append({k: v for k, v in row.items() if k != "parent_bbox_xyxy"})
        if has_box:
            associated.append(row)
    point = evaluate(manifest, "val", point_only, attempts, THRESHOLD)
    parent = evaluate(manifest, "val", associated, attempts, THRESHOLD)
    negatives = {
        (row["image_id"], cat)
        for row in manifest["images"]
        for cat in row.get("explicit_negative", [])
    }
    negative_cases = [
        row for row in point["cases"] if (row["image_id"], row["category"]) in negatives
    ]
    return {
        "schema": "rua.official_part_metrics.v1",
        "threshold": THRESHOLD,
        "point": point,
        "with_predicted_parent": parent,
        "accepted_detections_without_predicted_parent": sum(
            row["confidence"] >= THRESHOLD and "parent_bbox_xyxy" not in row for row in predictions
        ),
        "negatives": negative_summary(negative_cases),
        "negatives_by_category": {
            cat: negative_summary([row for row in negative_cases if row["category"] == cat])
            for cat in manifest["classes"]
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--attempts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "runs/A_part_preview_deps_20261209"))
    raw = MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA:
        raise ValueError("Frozen 83-image scoring manifest SHA mismatch")
    report = score(json.loads(raw), read_jsonl(args.predictions), read_jsonl(args.attempts))
    report["sha256"] = {
        "manifest": EXPECTED_SHA,
        "predictions": hashlib.sha256(args.predictions.read_bytes()).hexdigest(),
        "attempts": hashlib.sha256(args.attempts.read_bytes()).hexdigest(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
    for name in ("point", "with_predicted_parent"):
        print(name, json.dumps(report[name]["overall"]))
    print("negatives", json.dumps(report["negatives"]))


if __name__ == "__main__":
    main()
