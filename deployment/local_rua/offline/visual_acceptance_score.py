import argparse
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from visual_acceptance_collect import rows, save
from visual_acceptance_rules import frame_evidence, released_stationary_subcheck


def truth_state(timeline, step, target):
    if step < 10:
        return None
    window = [row["objects"][target] for row in timeline if step - 10 <= row["step"] <= step]
    assert len(window) == 11
    positions = np.array([row["position_m"] for row in window])
    displacement = float(np.linalg.norm(positions[:, None] - positions[None, :], axis=2).max())
    return (
        all(
            not row["robot_contact"]
            and row["nonrobot_contact"]
            and np.linalg.norm(row["linear_velocity_m_s"]) <= 0.02
            and np.linalg.norm(row["angular_velocity_rad_s"]) <= 0.2
            for row in window
        )
        and displacement <= 0.015
    )


def metrics(records, arm):
    counts = Counter()
    for row in records:
        status = row[arm]["status"]
        counts[status] += 1
        expected = row["truth_released_stationary"]
        if expected is None:
            counts["truth_unknown"] += 1
            continue
        counts["truth_positive" if expected else "truth_negative"] += 1
        if status == "unknown":
            counts["unknown_positive" if expected else "unknown_negative"] += 1
        else:
            counts[
                ("true_positive" if expected else "false_positive")
                if status == "pass"
                else ("false_negative" if expected else "true_negative")
            ] += 1
        if status == "pass" and not row["native_goal_now"]:
            counts["premature_full_goal_if_subcheck_misused"] += 1
    result = dict(counts)
    for key in (
        "pass",
        "fail",
        "unknown",
        "truth_positive",
        "truth_negative",
        "true_positive",
        "false_positive",
        "false_negative",
        "true_negative",
        "unknown_positive",
        "unknown_negative",
    ):
        result.setdefault(key, 0)
    result.update(
        total=len(records),
        coverage=(len(records) - counts["unknown"]) / len(records),
        false_pass_rate=counts["false_positive"] / counts["truth_negative"]
        if counts["truth_negative"]
        else None,
        miss_rate=counts["false_negative"] / counts["truth_positive"]
        if counts["truth_positive"]
        else None,
        positive_recall_including_unknown=counts["true_positive"] / counts["truth_positive"]
        if counts["truth_positive"]
        else None,
    )
    return result


def point_owner(mask, point, mapping):
    if point is None:
        return None
    x, y = (int(round(v)) for v in point)
    if not (0 <= y < mask.shape[0] and 0 <= x < mask.shape[1]):
        return None
    return mapping.get(int(mask[y, x]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    predictions = rows(args.predictions / "predictions.jsonl")
    by_id = {row["sample_id"]: row for row in predictions}
    assert len(by_id) == len(predictions)
    plan = json.loads((args.data / "plan.json").read_bytes())
    collection = json.loads((args.data / "collection.json").read_bytes())
    assert collection["verified"]
    findings, case_reports, frames, selected_geometry = [], [], [], []
    for case in plan["cases"]:
        directory = args.data / case["case_id"]
        inputs = rows(directory / "inputs.jsonl")
        timeline = rows(directory / "evaluation_only/timeline.jsonl")
        metadata = json.loads((directory / "evaluation_only/metadata.json").read_bytes())
        mapping = {value: key for key, value in metadata["object_index"].items()}
        evidence = []
        for row in inputs:
            prediction = by_id[row["sample_id"]]
            rgb = np.asarray(Image.open(directory / row["image"]).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
            with np.load(directory / row["geometry"]) as geometry:
                current = frame_evidence(row, prediction, geometry)
            evidence.append(current)
            window = evidence[-3:]
            parent = released_stationary_subcheck(window, with_part=False)
            part = released_stationary_subcheck(window, with_part=True)
            with np.load(directory / f"evaluation_only/f{row['step']:05d}_instances.npz") as data:
                mask = data["instances"]
                ownership = {
                    key: point_owner(mask, current[key], mapping)
                    for key in ("parent_xy", "part_xy")
                }
            for target in metadata["target_ids"]:
                native_index = next(
                    index for index, goal in enumerate(metadata["goals"]) if goal[1] == target
                )
                expected = truth_state(timeline, row["step"], target)
                records = dict(
                    sample_id=row["sample_id"],
                    case_id=case["case_id"],
                    target_id_evaluation_only=target,
                    step=row["step"],
                    truth_released_stationary=None if expected is None else bool(expected),
                    native_goal_now=timeline[row["step"]]["goal_values"][native_index],
                    parent_temporal=parent,
                    parent_and_part_temporal=part,
                    full_goal_parent_status="unknown",
                    full_goal_part_status="unknown",
                    full_goal_reason="reference_relation_and_color_identity_not_certified",
                )
                findings.append(records)
            selected_geometry.append(
                dict(
                    sample_id=row["sample_id"],
                    step=row["step"],
                    case_id=case["case_id"],
                    **ownership,
                    parent_point_available=current["parent_point"] is not None,
                    part_point_available=current["part_point"] is not None,
                    parent_on_target=ownership["parent_xy"] in metadata["target_ids"],
                    part_on_target=ownership["part_xy"] in metadata["target_ids"],
                    part_specific_correctness="not_labelled",
                )
            )
            frames.append((case, row, current, parent, part))
        subset = [r for r in findings if r["case_id"] == case["case_id"]]
        case_reports.append(
            dict(
                case_id=case["case_id"],
                frames=len(inputs),
                target_checks=len(subset),
                parent=metrics(subset, "parent_temporal"),
                parent_and_part=metrics(subset, "parent_and_part_temporal"),
                final_truth=timeline[-1],
            )
        )
    assert len(frames) == len(predictions) == collection["frames"]
    latencies = {
        key: dict(
            sum_s=sum(p[key] for p in predictions),
            p50_s=statistics.median(p[key] for p in predictions),
            p95_s=float(np.quantile([p[key] for p in predictions], 0.95)),
        )
        for key in ("detector_s", "part_increment_s", "total_s")
    }
    paired = Counter(
        f"{r['parent_temporal']['status']}->{r['parent_and_part_temporal']['status']}"
        for r in findings
    )
    positive_gain = sum(
        r["truth_released_stationary"] is True
        and r["parent_temporal"]["status"] != "pass"
        and r["parent_and_part_temporal"]["status"] == "pass"
        for r in findings
    )
    positive_loss = sum(
        r["truth_released_stationary"] is True
        and r["parent_temporal"]["status"] == "pass"
        and r["parent_and_part_temporal"]["status"] != "pass"
        for r in findings
    )
    report = dict(
        scope="Frozen historical diagnostic only, four trajectories from two task groups",
        groups=sorted({case["group"] for case in plan["cases"]}),
        frames=len(frames),
        target_checks=len(findings),
        cases=case_reports,
        parent=metrics(findings, "parent_temporal"),
        parent_and_part=metrics(findings, "parent_and_part_temporal"),
        paired_status_transitions=dict(paired),
        newly_accepted_true_subchecks=positive_gain,
        lost_true_subchecks=positive_loss,
        full_goal=dict(
            target_checks=len(findings),
            parent_pass=0,
            parent_and_part_pass=0,
            parent_unknown=len(findings),
            parent_and_part_unknown=len(findings),
            completion_quality_gain_demonstrated=False,
        ),
        point_geometry=dict(
            unique_parent_frames=sum(row["parent_point_available"] for row in selected_geometry),
            available_part_frames=sum(row["part_point_available"] for row in selected_geometry),
            parent_point_on_target=sum(row["parent_on_target"] for row in selected_geometry),
            part_point_on_target=sum(row["part_on_target"] for row in selected_geometry),
            part_specific_ground_truth=False,
        ),
        latency=latencies,
        inference_metadata=json.loads((args.predictions / "metadata.json").read_bytes()),
        text_tokens=0,
        token_usage_applicable=False,
        new_policy_episodes=0,
        training_decision="do_not_train_current_point_head_for_completion_yet",
        missing_evidence=[
            "reference region relation and instance color identity",
            "part-specific sim annotations and relevant articulated part state transitions",
            "independent layouts and held-out task evaluation",
        ],
    )
    save(args.out / "summary.json", report)
    for name, records in (
        ("paired_checks.jsonl", findings),
        ("point_geometry.jsonl", selected_geometry),
    ):
        (args.out / name).write_text(
            "".join(json.dumps(row) + "\n" for row in records), encoding="utf-8"
        )
    chosen = []
    for case in plan["cases"]:
        group = [item for item in frames if item[0]["case_id"] == case["case_id"]]
        chosen.extend(
            group[index]
            for index in sorted({0, len(group) // 3, len(group) * 2 // 3, len(group) - 1})
        )
    canvas = Image.new("RGB", (4 * 320, 4 * 365), "#f5f5f5")
    for index, (case, row, current, parent, part) in enumerate(chosen):
        image = Image.open(args.data / case["case_id"] / row["image"]).convert("RGB")
        draw = ImageDraw.Draw(image)
        for key, color in (("parent_xy", "lime"), ("part_xy", "magenta")):
            if current[key] is not None:
                x, y = current[key]
                draw.ellipse((x - 7, y - 7, x + 7, y + 7), outline=color, width=3)
        x, y = index % 4 * 320, index // 4 * 365
        canvas.paste(image.resize((320, 320)), (x, y + 42))
        draw = ImageDraw.Draw(canvas)
        draw.text((x + 3, y + 2), f"{case['case_id']} step {row['step']}", fill="black")
        draw.text(
            (x + 3, y + 17),
            f"released/still: {parent['status']} / +part {part['status']}",
            fill="black",
        )
        draw.text((x + 3, y + 29), "full goal: UNKNOWN", fill="black")
    canvas.save(args.out / "overview.jpg", quality=93)
    (args.out / "scorer_source.py").write_bytes(Path(__file__).read_bytes())
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "frames",
                    "target_checks",
                    "parent",
                    "parent_and_part",
                    "paired_status_transitions",
                    "point_geometry",
                    "latency",
                )
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
