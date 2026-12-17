import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from reliability_score import score_frame, summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    lookup = {r["frame_id"]: r for r in rows if r["split"] == "test"}
    result = json.loads((args.result / "result.json").read_text())
    predictions = [
        json.loads(line)
        for line in (args.result / "test_detections.jsonl").read_text().splitlines()
    ]
    if {p["frame_id"] for p in predictions} != set(lookup) or len(predictions) != len(lookup):
        raise ValueError("Missing or duplicated test frame")
    details = []
    invisible = []
    for prediction in predictions:
        row = lookup[prediction["frame_id"]]
        assert prediction["image_sha256"] == row["image_sha256"]
        assert (
            hashlib.sha256((args.data / row["image"]).read_bytes()).hexdigest()
            == row["image_sha256"]
        )
        truth = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        for item in row["instances"]:
            assert int((truth == item["mask_id"]).sum()) == item["visible_pixels"]
            if item["target"] == row["primary_target"] and not item["visible_pixels"]:
                invisible.append(
                    dict(
                        frame_id=row["frame_id"],
                        false_visible=any(
                            d["category"] == item["category"]
                            and d["confidence"] >= result["threshold"]
                            for d in prediction["detections"]
                        ),
                    )
                )
        scored = score_frame(row, truth, prediction["detections"], result["threshold"])
        for item in scored:
            item["is_manipulated_target"] = item["target"] == row["primary_target"]
            item["temporal_truth_state"] = row.get("temporal_truth", {}).get("state")
        details.extend(scored)
    summary = summarize(details)
    primary = [d for d in details if d["is_manipulated_target"]]
    primary_summary = summarize(primary)
    assert (
        summary["hits"] == result["test"]["hits"]
        and len(details) == result["test"]["visible_queries"]
    )
    assert (
        primary_summary["hits"] == result["primary_target_test"]["hits"]
        and len(primary) == result["primary_target_test"]["visible"]
    )
    grouped = defaultdict(list)
    for item in primary:
        grouped[item["temporal_truth_state"]].append(item)
    states = {
        state: dict(
            visible=len(values),
            hits=sum(v["hit"] for v in values),
            refused=sum(v["refused"] for v in values),
            hit_rate=sum(v["hit"] for v in values) / len(values),
        )
        for state, values in grouped.items()
    }
    report = dict(
        all_visible=summary,
        manipulated_target=primary_summary,
        state_breakdown=states,
        primary_invisible_queries=len(invisible),
        false_visible_on_invisible=sum(i["false_visible"] for i in invisible),
        passed_gt90_all_and_primary=summary["hit_rate"] > 0.9 and primary_summary["hit_rate"] > 0.9,
        single_dynamic_test_trajectory=True,
        real_world_validated=False,
        robot_actions=0,
    )
    (args.out / "acceptance.json").write_text(json.dumps(report, indent=2))
    (args.out / "details.json").write_text(json.dumps(details, indent=2))
    print(
        json.dumps(
            dict(
                all_hits=summary["hits"],
                all_visible=summary["visible_queries"],
                all_rate=summary["hit_rate"],
                primary_hits=primary_summary["hits"],
                primary_visible=len(primary),
                primary_rate=primary_summary["hit_rate"],
                states=states,
            )
        )
    )


if __name__ == "__main__":
    main()
