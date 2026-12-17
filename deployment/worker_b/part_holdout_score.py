import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "local_rua" / "evaluation"))
from part_metrics import evaluate, read_jsonl  # noqa: E402


def input_subset(manifest, ids):
    selected = set(ids)
    rows = [row for row in manifest["images"] if row["image_id"] in selected]
    if not ids or len(rows) != len(selected) or len(ids) != len(selected):
        raise ValueError("Partition contains duplicate or missing IDs")
    if any(row["split"] != "val" or row["status"] != "ok" for row in rows):
        raise ValueError("Partition must contain downloaded validation images")
    return {**manifest, "images": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--mask-dependencies", type=Path)
    args = parser.parse_args()
    if args.mask_dependencies:
        sys.path.insert(0, str(args.mask_dependencies.resolve()))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    partition = json.loads((args.run / "partition.json").read_text(encoding="utf-8"))
    plan = json.loads((args.run / "plan.json").read_text(encoding="utf-8"))
    expected_order = sorted(
        (r["image_id"] for r in manifest["images"] if r["split"] == "val" and r["status"] == "ok"),
        key=lambda image_id: hashlib.sha256(f"rua.part.holdout.v1/{image_id}".encode()).digest(),
    )
    cal_ids, test_ids = partition["calibration_image_ids"], partition["test_image_ids"]
    if cal_ids != expected_order[::2] or test_ids != expected_order[1::2]:
        raise ValueError("Partition does not match the predeclared SHA256 split")
    cal = input_subset(manifest, cal_ids)
    test = input_subset(manifest, test_ids)
    cal_attempts = read_jsonl(args.run / "calibration" / "attempts.jsonl")
    cal_predictions = read_jsonl(args.run / "calibration" / "predictions.jsonl")
    results = []
    for threshold in plan["threshold_grid"]:
        result = evaluate(cal, "val", cal_predictions, cal_attempts, threshold)
        counts = result["overall"]
        tp, fp, fn = counts["hits"], counts["known_false_positives"], counts["misses"]
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
        results.append({"threshold": threshold, "f1_adjudicable": f1, "overall": counts})
    choice = max(
        results,
        key=lambda r: (r["f1_adjudicable"], r["overall"]["point_recall"], r["threshold"]),
    )
    args.out.mkdir(parents=True, exist_ok=False)
    selection = {"candidates": results, "chosen": choice, "calibration_ids": cal_ids}
    (args.out / "selection.json").write_text(json.dumps(selection, indent=2), encoding="utf-8")
    test_result = evaluate(
        test,
        "val",
        read_jsonl(args.run / "test" / "predictions.jsonl"),
        read_jsonl(args.run / "test" / "attempts.jsonl"),
        choice["threshold"],
    )
    test_result["split"] = "paco_val_holdout"
    (args.out / "test_report.json").write_text(json.dumps(test_result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in test_result.items() if key != "cases"}))


if __name__ == "__main__":
    main()
