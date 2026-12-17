import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def analyze(details, manifest, model_summary):
    frames = {r["frame_id"]: r for r in manifest}
    expected = {
        (r["frame_id"], item["target"])
        for r in manifest
        if r["split"] == "test"
        for item in r["instances"]
        if item["visible_pixels"]
    }
    actual = {(r["frame_id"], r["target"]) for r in details}
    if expected != actual or len(actual) != len(details):
        raise ValueError("Test query denominator mismatch or duplicated predictions")
    clustered = defaultdict(list)
    per_size = defaultdict(list)
    for row in details:
        clustered[frames[row["frame_id"]]["scene_signature"]].append(row["hit"])
        pixels = row["visible_pixels"]
        bucket = "1_to_15" if pixels < 16 else "16_to_255" if pixels < 256 else "256_plus"
        per_size[bucket].append(row["hit"])
    rng = np.random.default_rng(20261203)
    totals = np.asarray([[sum(values), len(values)] for values in clustered.values()])
    draws = rng.integers(0, len(totals), size=(10000, len(totals)))
    sums = totals[draws].sum(axis=1)
    ratios = sums[:, 0] / sums[:, 1]
    hits = sum(r["hit"] for r in details)
    rate = hits / len(details)
    if model_summary["hits"] != hits or model_summary["visible_queries"] != len(details):
        raise ValueError("Model summary disagrees with strict details")
    groups = {
        key: dict(hits=sum(values), queries=len(values), rate=float(np.mean(values)))
        for key, values in per_size.items()
    }
    return dict(
        visible_queries=len(details),
        hits=hits,
        hit_rate=rate,
        point_threshold_gt90=rate > 0.90,
        distinct_test_scenes=len(totals),
        scene_macro_hit_rate=float(np.mean(totals[:, 0] / totals[:, 1])),
        scene_cluster_bootstrap95=np.quantile(ratios, [0.025, 0.975]).tolist(),
        bootstrap_note=(
            "Only four scene clusters; descriptive uncertainty, no population-level certification"
        ),
        per_visible_pixel_bucket=groups,
        minimum_camera_hit_rate=min(
            r["hit_rate"] for r in model_summary["breakdown"]["camera"].values()
        ),
        minimum_category_hit_rate=min(
            r["hit_rate"] for r in model_summary["breakdown"]["category"].values()
        ),
        repeated_instance_hit_rate=model_summary["breakdown"]["duplicate_class"]
        .get("True", {})
        .get("hit_rate"),
        false_positive_frames=model_summary["absent_frames_with_false_positive"],
        offline_localization_milestone_only=True,
        robot_task_success_measured=False,
        real_world_measured=False,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    details = json.loads((args.result / "test_details.json").read_text())
    manifest = [json.loads(line) for line in args.manifest.read_text().splitlines()]
    summary = json.loads((args.result / "test_summary.json").read_text())
    result = analyze(details, manifest, summary)
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
