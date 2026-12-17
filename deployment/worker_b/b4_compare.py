import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from b4_reliability_audit import read_rows

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from segmentation_locator import TargetQuery, resolve_detection  # noqa: E402


def counts(rows):
    return dict(
        visible=len(rows), hits=sum(r["hit"] for r in rows),
        refused=sum(r["refused"] for r in rows),
        wrong=sum(not r["hit"] and not r["refused"] for r in rows),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    complete = json.loads((args.run / "complete.json").read_text())
    predictions = read_rows(args.run / "predictions.jsonl")
    assert complete["complete"] and complete["trials"] == plan["trial_count"] == len(predictions)
    assert complete["checkpoint_sha256"] == plan["checkpoint_sha256"]
    expected = {(r["frame_id"], c) for r in plan["frames"] for c in plan["conditions"]}
    assert len({(p["frame_id"], p["condition"]) for p in predictions}) == len(predictions)
    assert {(p["frame_id"], p["condition"]) for p in predictions} == expected
    lookup = {r["frame_id"]: r for r in read_rows(args.data / "manifest.jsonl")}
    details, negatives, results = [], [], {}
    for prediction in predictions:
        row = lookup[prediction["frame_id"]]
        assert prediction["image_sha256"] == row["image_sha256"]
        assert prediction["pixel_sha256"] == row["pixel_sha256"]
        truth = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        by_category = defaultdict(list)
        for item in row["instances"]:
            if item["visible_pixels"]:
                by_category[item["category"]].append(item)
        ranks = {}
        for items in by_category.values():
            items.sort(key=lambda i: (i["bbox_xyxy"][0] + i["bbox_xyxy"][2], i["bbox_xyxy"][1]))
            ranks.update({i["target"]: rank for rank, i in enumerate(items)})
        for item in row["instances"]:
            selected = resolve_detection(
                prediction["detections"],
                TargetQuery(item["target"], item["category"], ranks.get(item["target"])),
                plan["threshold"],
            )
            point = None if selected is None else selected["anchor_xy"]
            hit = point is not None and truth[point[1], point[0]] == item["mask_id"]
            details.append(dict(
                frame_id=row["frame_id"], condition=prediction["condition"],
                target=item["target"], camera=row["camera"], pixels=item["visible_pixels"],
                primary=item["target"] == row["primary_target"],
                hit=bool(hit), refused=point is None, anchor_xy=point,
            ))
        absent = {d["category"] for d in prediction["detections"]
                  if d["confidence"] >= plan["threshold"]} - {
                      i["category"] for i in row["instances"]}
        negatives.append(dict(frame_id=row["frame_id"], condition=prediction["condition"],
                              absent_categories=sorted(absent)))
    for condition in plan["conditions"]:
        rows = [r for r in details if r["condition"] == condition]
        visible = [r for r in rows if r["pixels"]]
        invisible = [r for r in rows if not r["pixels"]]
        timings = [r["latency_s"] for r in predictions
                   if r["condition"] == condition and r["warm"]]
        results[condition] = dict(
            **counts(visible), primary=counts([r for r in visible if r["primary"]]),
            wrist=counts([r for r in visible if r["camera"] == "robot0_eye_in_hand"]),
            invisible=len(invisible), false_visible=sum(not r["refused"] for r in invisible),
            absent_category_frames=sum(bool(r["absent_categories"]) for r in negatives
                                       if r["condition"] == condition),
            latency_s=dict(p50=float(np.percentile(timings, 50)),
                           p95=float(np.percentile(timings, 95)), mean=float(np.mean(timings))),
        )
    baseline = {(r["frame_id"], r["target"]): r for r in details
                if r["condition"] == "full640" and r["pixels"]}
    for condition in plan["conditions"]:
        rows = [r for r in details if r["condition"] == condition and r["pixels"]]
        results[condition]["gained_hits"] = sum(
            r["hit"] and not baseline[r["frame_id"], r["target"]]["hit"] for r in rows)
        results[condition]["lost_hits"] = sum(
            not r["hit"] and baseline[r["frame_id"], r["target"]]["hit"] for r in rows)
    report = dict(
        results=results, validation_only=True, changes_weights=False,
        changes_threshold=False, new_test_evaluated=False, model_calls=complete["model_calls"]
    )
    args.out.mkdir(exist_ok=False)
    for name, value in [
        ("summary", report), ("details", details), ("negative_categories", negatives)
    ]:
        (args.out / f"{name}.json").write_text(json.dumps(value, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
