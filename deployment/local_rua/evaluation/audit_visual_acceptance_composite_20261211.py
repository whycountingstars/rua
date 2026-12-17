import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def label(timeline, step, target, goal_index):
    if step < 10:
        return dict(status="unknown", reasons=["insufficient_past_window"])
    by_step = {r["step"]: r for r in timeline}
    if len(by_step) != len(timeline):
        raise ValueError("duplicate_timeline_step")
    selected = [by_step[s] for s in range(step - 10, step + 1)]
    objects = [r["objects"][target] for r in selected]
    positions = [np.asarray(o["position_m"]) for o in objects]
    motion = max(float(np.linalg.norm(a - b)) for a in positions for b in positions)
    criteria = dict(
        desired_relation_persistent=all(r["goal_values"][goal_index] for r in selected),
        robot_contact_absent=not any(o["robot_contact"] for o in objects),
        nonrobot_contact_present=all(o["nonrobot_contact"] for o in objects),
        linear_speed_small=max(np.linalg.norm(o["linear_velocity_m_s"]) for o in objects) <= 0.02,
        angular_speed_small=max(np.linalg.norm(o["angular_velocity_rad_s"]) for o in objects)
        <= 0.2,
        position_stable=motion <= 0.015,
    )
    criteria = {key: bool(value) for key, value in criteria.items()}
    return dict(
        status="pass" if all(criteria.values()) else "fail",
        reasons=[k for k, v in criteria.items() if not v],
        criteria=criteria,
        position_displacement_m=motion,
        window_steps=[step - 10, step],
        diagnostic_only=True,
        support_force_and_normal_validated=False,
    )


def intervals(steps):
    groups = []
    for step in steps:
        if not groups or step != groups[-1][-1] + 1:
            groups.append([step])
        else:
            groups[-1].append(step)
    return [[g[0], g[-1]] for g in groups]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--a-package", type=Path, required=True)
    parser.add_argument("--visibility-reference", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, package, out = args.root.resolve(), args.a_package.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    old = root / "runs/A_visual_acceptance_20261210_v2"
    plan = json.loads((old / "plan.json").read_bytes())
    old_checks = {
        (r["sample_id"], r["target_id_evaluation_only"]): r
        for r in rows(root / "runs/A_visual_acceptance_20261210_review_v1/paired_checks.jsonl")
    }
    a_rows = rows(package / "evaluation_only/composite_checks.jsonl")
    a_checks = {(r["sample_id"], r["target_id_evaluation_only"]): r for r in a_rows}
    assert len(a_checks) == len(a_rows)
    independent, full_control, cases, hashes = [], [], [], {}
    causality_count = 0
    for case in plan["cases"]:
        directory = old / case["case_id"]
        timeline = rows(directory / "evaluation_only/timeline.jsonl")
        metadata = json.loads((directory / "evaluation_only/metadata.json").read_bytes())
        inputs = rows(directory / "inputs.jsonl")
        assert [r["step"] for r in timeline] == list(range(len(timeline)))
        for path in (
            directory / "evaluation_only/timeline.jsonl",
            directory / "evaluation_only/metadata.json",
            directory / "inputs.jsonl",
        ):
            hashes[str(path.relative_to(root))] = sha(path)
        local, target_reports = [], []
        for target in metadata["target_ids"]:
            goal_index = next(i for i, goal in enumerate(metadata["goals"]) if goal[1] == target)
            control = []
            for step in range(len(timeline)):
                result = label(timeline, step, target, goal_index)
                control_row = dict(case_id=case["case_id"], target_id=target, step=step, **result)
                control.append(control_row)
                full_control.append(control_row)
            for r in inputs:
                sid, step = r["sample_id"], r["step"]
                result = label(timeline, step, target, goal_index)
                a = a_checks[(sid, target)]
                assert result == a["composite_diagnostic"], (sid, target)
                assert metadata["goals"][goal_index] == a["target_goal_evaluation_only"]
                assert timeline[step]["goal_values"][goal_index] == a["native_relation_now"]
                for arm in ("parent_temporal", "parent_and_part_temporal"):
                    assert a["proxy_outputs"][arm] == old_checks[(sid, target)][arm]
                assert a["full_visual_backend_available"] is False
                assert a["full_visual_output"]["status"] == "unknown"
                assert label(timeline[: step + 1], step, target, goal_index) == result
                future_changed = timeline[: step + 1] + [dict(step=-999)]
                assert label(future_changed, step, target, goal_index) == result
                causality_count += 1
                row = dict(
                    sample_id=sid,
                    case_id=case["case_id"],
                    step=step,
                    target_id=target,
                    composite=result,
                    native_relation=timeline[step]["goal_values"][goal_index],
                    parent=old_checks[(sid, target)]["parent_temporal"]["status"],
                    part=old_checks[(sid, target)]["parent_and_part_temporal"]["status"],
                )
                local.append(row)
                independent.append(row)
            positive_steps = [r["step"] for r in control if r["status"] == "pass"]
            target_reports.append(
                dict(
                    target_id=target,
                    native_relation_intervals=intervals(
                        [r["step"] for r in timeline if r["goal_values"][goal_index]]
                    ),
                    composite_control_intervals=intervals(positive_steps),
                    composite_control_counts=dict(Counter(r["status"] for r in control)),
                    sampled_positive_steps=[
                        r["step"]
                        for r in local
                        if r["target_id"] == target and r["composite"]["status"] == "pass"
                    ],
                    final_composite=control[-1]["status"],
                    final_native=timeline[-1]["goal_values"][goal_index],
                )
            )
        cases.append(
            dict(
                case_id=case["case_id"],
                frames=len(inputs),
                target_checks=len(local),
                composite_counts=dict(Counter(r["composite"]["status"] for r in local)),
                targets=target_reports,
            )
        )
    counts = dict(Counter(r["composite"]["status"] for r in independent))
    proxy_cross = {
        arm: dict(Counter(f"{r['composite']['status']}->{r[arm]}" for r in independent))
        for arm in ("parent", "part")
    }
    a_summary = json.loads((package / "summary.json").read_bytes())
    assert counts == a_summary["composite_diagnostic_counts"]
    assert len(independent) == len(a_checks) == 229
    proxy_false_pass = [
        r for r in independent if r["parent"] == "pass" and r["composite"]["status"] == "fail"
    ]
    relation_false_pass = [
        r for r in independent if r["native_relation"] and r["composite"]["status"] == "fail"
    ]
    assert len(proxy_false_pass) == a_summary["proxy_pass_composite_negative"]
    assert len(relation_false_pass) == a_summary["native_relation_true_composite_negative"]
    positives = [r for r in independent if r["composite"]["status"] == "pass"]
    assert sorted({r["case_id"] for r in positives}) == a_summary["positive_case_ids"]
    assert sorted({r["target_id"] for r in positives}) == a_summary["positive_target_ids"]
    for path in (
        package / "summary.json",
        package / "evaluation_only/composite_checks.jsonl",
        package / "plan.json",
    ):
        hashes[str(path.relative_to(root))] = sha(path)
    result = dict(
        time_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        cases=cases,
        frames=sum(c["frames"] for c in cases),
        checks=len(independent),
        composite_counts=counts,
        proxy_cross=proxy_cross,
        proxy_pass_composite_fail=len(proxy_false_pass),
        native_true_composite_fail=len(relation_false_pass),
        positive_case_ids=sorted({r["case_id"] for r in positives}),
        positive_target_ids=sorted({r["target_id"] for r in positives}),
        truncated_and_future_mutation_checks=causality_count,
        limitations=[
            "Scoring labels only. No visual completion backend or training qualification.",
            "Native target relations and contact proxies are not expert completion truth.",
            "Thirty sampled positives are correlated frames of one target in one history.",
        ],
        model_calls=0,
        simulation_calls=0,
        gpu_calls=0,
    )
    save(out / "review.json", result)
    save(out / "hashes.json", hashes)
    if args.visibility_reference:
        predictions = {
            r["sample_id"]: r
            for r in rows(
                root / "runs/A_visual_acceptance_20261210_predictions_v1/predictions.jsonl"
            )
        }
        visibility = []
        for positive in positives:
            directory = old / positive["case_id"]
            metadata = json.loads((directory / "evaluation_only/metadata.json").read_bytes())
            identity = metadata["object_index"][positive["target_id"]]
            with np.load(
                directory / f"evaluation_only/f{positive['step']:05d}_instances.npz"
            ) as data:
                mask = data["instances"] == identity
            hits = []
            for prediction in predictions[positive["sample_id"]]["parents"]:
                if prediction["category"] != "mug" or prediction["confidence"] < 0.35:
                    continue
                box = np.asarray(prediction["bbox_xyxy"])
                x, y = np.rint((box[:2] + box[2:]) * 0.5).astype(int)
                hits.append(
                    bool(mask[y, x]) if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] else False
                )
            visibility.append(
                dict(
                    sample_id=positive["sample_id"],
                    target_visible_pixels=int(mask.sum()),
                    touches_image_edge=bool(
                        np.any(mask[0])
                        or np.any(mask[-1])
                        or np.any(mask[:, 0])
                        or np.any(mask[:, -1])
                    ),
                    any_parent_center_on_target=any(hits),
                )
            )
        reference = json.loads(args.visibility_reference.read_bytes())
        assert visibility == reference["records"]
        save(
            out / "visibility_review.json",
            dict(
                records=visibility,
                count=len(visibility),
                reference_sha256=sha(args.visibility_reference),
                evaluation_only=True,
                all_visible=all(r["target_visible_pixels"] > 0 for r in visibility),
                all_edge_truncated=all(r["touches_image_edge"] for r in visibility),
                all_have_candidate_parent=all(r["any_parent_center_on_target"] for r in visibility),
                not_identity_or_relation_validation=True,
            ),
        )
    save(
        out / "counterexamples.json",
        dict(proxy_false_pass=proxy_false_pass, native_true_composite_fail=relation_false_pass),
    )
    for name, content in (
        ("independent_checks.jsonl", independent),
        ("control_step_checks.jsonl", full_control),
    ):
        (out / name).write_text("".join(json.dumps(r) + "\n" for r in content), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
