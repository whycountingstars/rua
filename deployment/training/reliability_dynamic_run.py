import argparse
import hashlib
import json
from pathlib import Path

from reliability_run import evaluate, predict, write
from ultralytics import YOLO


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-result", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result = json.loads((args.model_result / "result.json").read_text())
    weights = args.model_result / "snapshot.pt"
    if not weights.exists():
        weights = args.model_result / "selected.pt"
    if not weights.exists():
        weights = args.model_result / "best.pt"
    assert hashlib.sha256(weights.read_bytes()).hexdigest() == result["checkpoint_sha256"]
    plan = json.loads((args.data / "plan.json").read_text())
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    model = YOLO(str(weights))
    if any(row.get("split") == "train" for row in rows):
        rows = [row for row in rows if row.get("split") == "test"]
    predictions = predict(model, args.data, rows, plan["classes"], args.out, "dynamic")
    summary, details, negative = evaluate(args.data, predictions, result["threshold"])
    primary_by_frame = {r["frame_id"]: r.get("primary_target") for r in rows}
    primary = [
        d
        for d in details
        if primary_by_frame[d["frame_id"]] is not None
        and d["target"] == primary_by_frame[d["frame_id"]]
    ]
    primary_summary = dict(
        visible=len(primary),
        hits=sum(d["hit"] for d in primary),
        refused=sum(d["refused"] for d in primary),
    )
    primary_summary["hit_rate"] = primary_summary["hits"] / len(primary) if primary else None
    false_visible = []
    states = {r["frame_id"]: r.get("temporal_truth", {}).get("state", "unknown") for r in rows}
    for row, detections in predictions:
        for item in row["instances"]:
            if not item["visible_pixels"]:
                false_visible.append(
                    dict(
                        frame_id=row["frame_id"],
                        false_visible=any(
                            d["category"] == item["category"]
                            and d["confidence"] >= result["threshold"]
                            for d in detections
                        ),
                    )
                )
    for detail in details:
        detail["temporal_truth_state"] = states[detail["frame_id"]]
    groups = {}
    for state in sorted(set(states.values())):
        selected = [r for r in details if r["temporal_truth_state"] == state]
        groups[state] = dict(
            visible=len(selected),
            hits=sum(r["hit"] for r in selected),
            refused=sum(r["refused"] for r in selected),
        )
    write(args.out / "details.json", details)
    write(
        args.out / "result.json",
        dict(
            summary=summary,
            primary_target_summary=primary_summary,
            state_breakdown=groups,
            invisible_queries=len(false_visible),
            false_visible_on_invisible=sum(r["false_visible"] for r in false_visible),
            checkpoint_sha256=result["checkpoint_sha256"],
            threshold=result["threshold"],
            scope="Fixed one-trajectory offline challenge; no tuning, no model-controlled actions",
            model_predicts_temporal_state=False,
            actions=0,
        ),
    )
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
