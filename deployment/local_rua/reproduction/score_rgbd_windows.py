import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/runtime"))
from planner_client import normalized_usage  # noqa: E402
from rgbd_evidence import polygon_mask  # noqa: E402


def read(path):
    return json.loads(path.read_text("utf-8"))


def rows(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def metrics(checks, arm):
    counts = Counter(r["arms"][arm] for r in checks)
    positives = [row for row in checks if row["truth"]["status"] == "pass"]
    negatives = [row for row in checks if row["truth"]["status"] == "fail"]
    return dict(
        total=len(checks),
        counts={key: counts[key] for key in ["pass", "fail", "unknown"]},
        coverage=(counts["pass"] + counts["fail"]) / len(checks),
        truth_positive=len(positives),
        truth_negative=len(negatives),
        false_pass=sum(r["arms"][arm] == "pass" for r in negatives),
        true_pass=sum(r["arms"][arm] == "pass" for r in positives),
        positive_recall_including_unknown=sum(r["arms"][arm] == "pass" for r in positives)
        / len(positives)
        if positives
        else None,
        false_negative=sum(r["arms"][arm] == "fail" for r in positives),
        unknown_positive=sum(r["arms"][arm] == "unknown" for r in positives),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--measurements", type=Path, required=True)
    args = parser.parse_args()
    out = args.measurements
    measurement_plan = read(out / "plan.json")
    ground = Path(measurement_plan["source_groundings"])
    plan = read(ground / "plan.json")
    calls = {call["call_id"]: call for call in plan["calls"]}
    groundings = {row["call_id"]: row for row in read(ground / "groundings.json")}
    predicted = read(out / "predictions.json")
    source = ROOT / "runs/A_visual_acceptance_20261210_v2"
    labels_path = (
        ROOT
        / "runs/A_visual_acceptance_20261211_composite_v1/evaluation_only/composite_checks.jsonl"
    )
    labels = {(r["sample_id"], r["target_id_evaluation_only"]): r for r in rows(labels_path)}
    checked, geometry_scores = [], []
    for prediction in predicted:
        call = calls[prediction["call_id"]]
        target = (
            ["porcelain_mug_1", "white_yellow_mug_1"][prediction["goal_index"]]
            if prediction["case"] == "multi_staged"
            else "white_yellow_mug_1"
        )
        label = labels[(prediction["sample_id"], target)]
        checked.append(
            dict(
                **prediction, target_id_evaluation_only=target, truth=label["composite_diagnostic"]
            )
        )
        metadata = read(source / prediction["case"] / "evaluation_only/metadata.json")
        target_index = metadata["object_index"][target]
        grounding = groundings[prediction["call_id"]]
        for index, row in enumerate(call["inputs"]):
            mask_file = (
                source / prediction["case"] / f"evaluation_only/f{row['step']:05d}_instances.npz"
            )
            with np.load(mask_file, allow_pickle=False) as data:
                truth_mask = data["instances"]
            polygon = (
                None
                if grounding["status"] != "ok"
                else grounding["frames"][index]["goals"][prediction["goal_index"]][
                    "target_body_polygon"
                ]
            )
            mask = polygon_mask(polygon)
            purity = (
                None
                if mask is None or not mask.any()
                else float(np.mean(truth_mask[mask.astype(bool)] == target_index))
            )
            tracked = prediction["body_motion"].get("tracked_pixels", [])
            correct_tracks = []
            for track in tracked:
                x, y = np.rint(track[index]).astype(int)
                correct_tracks.append(
                    bool(0 <= x < 640 and 0 <= y < 640 and truth_mask[y, x] == target_index)
                )
            part_records = prediction["part_motion"].get("points", [])
            part_owner = None
            if len(part_records) == 3:
                x, y = np.rint(part_records[index]["point_xy"]).astype(int)
                part_owner = bool(
                    0 <= x < 640 and 0 <= y < 640 and truth_mask[y, x] == target_index
                )
            geometry_scores.append(
                dict(
                    call_id=prediction["call_id"],
                    sample_id=row["sample_id"],
                    goal_id=prediction["goal_id"],
                    polygon_target_purity=purity,
                    tracked_points=len(correct_tracks),
                    tracked_points_on_target=sum(correct_tracks),
                    handle_point_on_target_body=part_owner,
                    part_specific_handle_correctness="not_annotated",
                    used_for_prediction=False,
                )
            )
    ground_usage = Counter()
    for response in sorted((ground / "requests").glob("*_response.json")):
        for key, value in normalized_usage(read(response)["usage"]).items():
            if value is not None:
                ground_usage[key] += value
    previous = read(ROOT / "runs/A_repro_20261211_visual_baseline_v2/review.json")
    grounding_receipt = read(ground / "receipt.json")
    grounding_wait = grounding_receipt["accounting"]["model_wait_s"]
    combined_tokens = {
        key: value + previous["token_usage"].get(key, 0) for key, value in ground_usage.items()
    }
    motion_counts = Counter(row["body_motion"]["status"] for row in checked)
    part_counts = Counter(row["part_motion"]["status"] for row in checked)
    arms = measurement_plan["comparison_arms"]
    report = dict(
        checks=len(checked),
        scene_groups=2,
        independent_positive_targets=1,
        metrics={arm: metrics(checked, arm) for arm in arms},
        body_motion_counts=dict(motion_counts),
        part_motion_counts=dict(part_counts),
        grounding_requests=grounding_receipt["requests"],
        grounding_usage=dict(ground_usage),
        grounding_model_wait_s=grounding_wait,
        cumulative_api_calls=grounding_receipt["requests"]
        + previous["actual_api_responses_including_recovered"],
        cumulative_tokens=combined_tokens,
        cumulative_model_wait_exact_s=None,
        cumulative_wait_bounds_s=[
            value + grounding_wait for value in previous["all_eight_model_wait_bounds_s"]
        ],
        body_part_paired=dict(
            unchanged=sum(
                row["arms"]["rgbd_body_proxy"] == row["arms"]["rgbd_body_part_proxy"]
                for row in checked
            ),
            body_pass_lost=sum(
                row["arms"]["rgbd_body_proxy"] == "pass"
                and row["arms"]["rgbd_body_part_proxy"] != "pass"
                for row in checked
            ),
            false_passes_removed=sum(
                row["arms"]["rgbd_body_proxy"] == "pass"
                and row["arms"]["rgbd_body_part_proxy"] != "pass"
                and row["truth"]["status"] == "fail"
                for row in checked
            ),
        ),
        grounding_geometry=dict(
            frame_goal_checks=len(geometry_scores),
            polygons_available=sum(
                row["polygon_target_purity"] is not None for row in geometry_scores
            ),
            polygons_purity_at_least_90pct=sum(
                row["polygon_target_purity"] is not None and row["polygon_target_purity"] >= 0.9
                for row in geometry_scores
            ),
            tracked_points=sum(row["tracked_points"] for row in geometry_scores),
            tracked_points_on_target=sum(
                row["tracked_points_on_target"] for row in geometry_scores
            ),
            handles_available=sum(
                row["handle_point_on_target_body"] is not None for row in geometry_scores
            ),
            handles_on_target_body=sum(
                row["handle_point_on_target_body"] is True for row in geometry_scores
            ),
        ),
        reference_reasons=dict(
            Counter(row["reason"] for p in checked for row in p["reference_measurements"])
        ),
        support_certified=False,
        online_control_qualified=False,
        training_approved=False,
        labels_sha256=sha(labels_path),
        limits=[
            "three_observations_do_not_certify_11_step_support_contact_or_object_rotation",
            "purely_geometric_motion_is_not_task_completion",
            "model_polygons_not_independently_trained_or_calibrated",
            "right_of_caddy_does_not_define_official_hidden_region",
            "two_positives_same_history_object_no_independent_positive_layouts",
        ],
    )
    save(out / "scored_checks.json", checked)
    save(out / "geometry_scoring_only.json", geometry_scores)
    save(out / "review.json", report)
    (out / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
