import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from visual_acceptance_binding import load_frame, require, save_json, seal_frame, sha256
from visual_acceptance_rules import frame_evidence, released_stationary_subcheck


def rows(path):
    return [json.loads(line) for line in Path(path).read_bytes().splitlines() if line]


def write_rows(path, records):
    Path(path).write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")


def composite_truth(timeline, step, target, goal_index):
    if step < 10:
        return dict(status="unknown", reasons=["insufficient_past_window"])
    require(0 <= step < len(timeline), "timeline_step_outside_record")
    window = timeline[step - 10 : step + 1]
    require([row["step"] for row in window] == list(range(step - 10, step + 1)), "timeline_gap")
    objects = [row["objects"][target] for row in window]
    positions = np.asarray([row["position_m"] for row in objects])
    motion = float(np.linalg.norm(positions[:, None] - positions[None, :], axis=2).max())
    criteria = dict(
        desired_relation_persistent=all(row["goal_values"][goal_index] for row in window),
        robot_contact_absent=all(not row["robot_contact"] for row in objects),
        nonrobot_contact_present=all(row["nonrobot_contact"] for row in objects),
        linear_speed_small=all(
            np.linalg.norm(row["linear_velocity_m_s"]) <= 0.02 for row in objects
        ),
        angular_speed_small=all(
            np.linalg.norm(row["angular_velocity_rad_s"]) <= 0.2 for row in objects
        ),
        position_stable=motion <= 0.015,
    )
    return dict(
        status="pass" if all(criteria.values()) else "fail",
        reasons=[key for key, value in criteria.items() if not value],
        criteria=criteria,
        position_displacement_m=motion,
        window_steps=[step - 10, step],
        diagnostic_only=True,
        support_force_and_normal_validated=False,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--previous-review", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "evaluation_only").mkdir()
    plan = json.loads((args.data / "plan.json").read_bytes())
    predictions = rows(args.predictions / "predictions.jsonl")
    by_id = {row["sample_id"]: row for row in predictions}
    require(len(by_id) == len(predictions), "duplicate_prediction_id")
    previous = {
        (row["sample_id"], row["target_id_evaluation_only"]): row
        for row in rows(args.previous_review / "paired_checks.jsonl")
    }
    frozen = dict(
        created_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        purpose="Historical geometry binding and composite scoring diagnostics",
        geometry_provenance="post_hoc; cannot supply historical pre-inference binding",
        future_requests_must_load_bound_frame_before_geometry_use=True,
        source_plan_sha256=sha256((args.data / "plan.json").read_bytes()),
        predictions_sha256=sha256((args.predictions / "predictions.jsonl").read_bytes()),
        source_review_sha256=sha256((args.previous_review / "paired_checks.jsonl").read_bytes()),
        thresholds=dict(
            window_steps=10, max_displacement_m=0.015, max_speed_m_s=0.02, max_omega_rad_s=0.2
        ),
        trained=False,
        new_model_calls=0,
        new_simulation_calls=0,
        full_visual_backend_available=False,
        source_hashes={},
    )
    for path in sorted(args.data.glob("*/inputs.jsonl")):
        for source in (
            path,
            path.parent / "evaluation_only/timeline.jsonl",
            path.parent / "evaluation_only/metadata.json",
        ):
            frozen["source_hashes"][str(source)] = sha256(source.read_bytes())
    save_json(args.out / "plan.json", frozen)
    records, provenance, cases = [], [], []
    for case in plan["cases"]:
        source = args.data / case["case_id"]
        destination = args.out / case["case_id"]
        destination.mkdir()
        inputs = rows(source / "inputs.jsonl")
        metadata = json.loads((source / "evaluation_only/metadata.json").read_bytes())
        timeline = rows(source / "evaluation_only/timeline.jsonl")
        require(
            [row["step"] for row in timeline] == list(range(len(timeline))),
            "timeline_not_contiguous",
        )
        evidence, bound_rows, local = [], [], []
        for row in inputs:
            bound, lineage = seal_frame(source, row, destination)
            bound_rows.append(bound)
            provenance.append(lineage)
            _, geometry = load_frame(
                destination,
                bound,
                expected_sample_id=row["sample_id"],
                expected_step=row["step"],
                expected_camera=row["camera"],
            )
            current = frame_evidence(bound, by_id[row["sample_id"]], geometry)
            evidence.append(current)
            outputs = {
                "parent_temporal": released_stationary_subcheck(evidence[-3:], with_part=False),
                "parent_and_part_temporal": released_stationary_subcheck(
                    evidence[-3:], with_part=True
                ),
            }
            for target in metadata["target_ids"]:
                index = next(i for i, goal in enumerate(metadata["goals"]) if goal[1] == target)
                truth = composite_truth(timeline, row["step"], target, index)
                original = previous[(row["sample_id"], target)]
                require(all(outputs[k] == original[k] for k in outputs), "derived_proxy_changed")
                record = dict(
                    sample_id=row["sample_id"],
                    case_id=case["case_id"],
                    step=row["step"],
                    target_id_evaluation_only=target,
                    target_goal_evaluation_only=metadata["goals"][index],
                    composite_diagnostic=truth,
                    native_relation_now=timeline[row["step"]]["goal_values"][index],
                    native_relation_true_but_composite_fail=bool(
                        timeline[row["step"]]["goal_values"][index] and truth["status"] == "fail"
                    ),
                    proxy_outputs=outputs,
                    full_visual_backend_available=False,
                    full_visual_output=dict(
                        status="unknown", reason="full_visual_backend_unavailable"
                    ),
                )
                local.append(record)
                records.append(record)
        write_rows(destination / "inputs.jsonl", bound_rows)
        counts = Counter(row["composite_diagnostic"]["status"] for row in local)
        cases.append(
            dict(
                case_id=case["case_id"],
                group=case["group"],
                frames=len(inputs),
                target_checks=len(local),
                composite_counts=dict(counts),
                native_relation_true=sum(row["native_relation_now"] for row in local),
                native_relation_true_but_composite_fail=sum(
                    row["native_relation_true_but_composite_fail"] for row in local
                ),
            )
        )
    counts = Counter(row["composite_diagnostic"]["status"] for row in records)
    positives = [row for row in records if row["composite_diagnostic"]["status"] == "pass"]
    mistakes = [
        row
        for row in records
        if row["proxy_outputs"]["parent_temporal"]["status"] == "pass"
        and row["composite_diagnostic"]["status"] == "fail"
    ]
    summary = dict(
        frames=len(provenance),
        target_checks=len(records),
        cases=cases,
        composite_diagnostic_counts=dict(counts),
        positive_case_ids=sorted({row["case_id"] for row in positives}),
        positive_target_ids=sorted({row["target_id_evaluation_only"] for row in positives}),
        positive_proxy_statuses=dict(
            Counter(row["proxy_outputs"]["parent_temporal"]["status"] for row in positives)
        ),
        proxy_pass_composite_negative=len(mistakes),
        native_relation_true_composite_negative=sum(
            row["native_relation_true_but_composite_fail"] for row in records
        ),
        full_visual_backend_available=False,
        full_visual_performance_measured=False,
        bound_replay_proxy_outputs_identical=True,
        historical_preinference_geometry_binding_proven=False,
        training_ready=False,
        blockers=[
            "full composite positives cover only a historical task/target",
            "color identity and reference relation backend absent",
            "support force/normal validation and independent layouts absent",
        ],
        new_model_calls=0,
        new_simulation_calls=0,
    )
    write_rows(args.out / "evaluation_only/composite_checks.jsonl", records)
    write_rows(args.out / "binding_provenance.jsonl", provenance)
    save_json(args.out / "summary.json", summary)
    for path in Path(__file__).parent.glob("visual_acceptance_*bound*.py"):
        (args.out / path.name).write_bytes(path.read_bytes())
    for path in (Path(__file__), Path(__file__).with_name("visual_acceptance_binding.py")):
        (args.out / path.name).write_bytes(path.read_bytes())
    require(
        all(
            sha256(Path(path).read_bytes()) == digest
            for path, digest in frozen["source_hashes"].items()
        ),
        "source_modified",
    )
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
