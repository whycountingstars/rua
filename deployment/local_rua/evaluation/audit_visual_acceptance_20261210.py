import argparse
import ast
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def point(geometry, xy):
    if xy is None:
        return None
    x, y = np.rint(xy).astype(int)
    depth = geometry["depth"]
    if not (0 <= y < depth.shape[0] and 0 <= x < depth.shape[1]):
        return None
    z = depth[y, x]
    if not np.isfinite(z) or z <= 0:
        return None
    camera = np.linalg.inv(geometry["intrinsic"]) @ np.array([x, y, 1]) * z
    return (geometry["cam2world"] @ np.append(camera, 1))[:3]


def observe(row, prediction, geometry, thresholds):
    parents = [
        p
        for p in prediction["parents"]
        if p["category"] == "mug" and p["confidence"] >= thresholds["parent_confidence"]
    ]
    result = dict(
        step=row["step"],
        count=len(parents),
        parent_xy=None,
        part_xy=None,
        parent=None,
        part=None,
        eef=np.array(row["eef_world_m"]),
        opened=min(map(abs, row["gripper_qpos"])) > thresholds["gripper_open_min_abs_qpos"],
    )
    if len(parents) == 1:
        box = np.array(parents[0]["bbox_xyxy"])
        result["parent_xy"] = (box[:2] + box[2:]) * 0.5
        linked = [
            p
            for p in prediction["parts"]
            if p["category"] == "mug:handle"
            and np.max(np.abs(np.array(p["parent_bbox_xyxy"]) - box)) <= 0.01
        ]
        if len(linked) == 1:
            result["part_xy"] = linked[0]["point_xy"]
        for key in ("parent", "part"):
            result[key] = point(geometry, result[key + "_xy"])
    return result


def decide(history, thresholds, include_part):
    latest = history[-1]["step"]
    if len(history) < 3 or [x["step"] for x in history[-3:]] != [latest - 10, latest - 5, latest]:
        return "unknown", "insufficient_fixed_grid_history"
    window = history[-3:]
    if any(x["count"] != 1 for x in window):
        return "unknown", "instance_ambiguous_or_missing"
    keys = ("parent", "part") if include_part else ("parent",)
    if any(x[key] is None for x in window for key in keys):
        return "unknown", "required_point_missing"
    for key in keys:
        points = np.array([x[key] for x in window])
        for i in range(3):
            if np.linalg.norm(points[i] - window[i]["eef"]) < thresholds["eef_clearance_min_m"]:
                return "fail", "motion_or_closed_gripper_or_near_eef"
            for j in range(i):
                if np.linalg.norm(points[i] - points[j]) > thresholds["visual_motion_max_m"]:
                    return "fail", "motion_or_closed_gripper_or_near_eef"
    if not all(x["opened"] for x in window):
        return "fail", "motion_or_closed_gripper_or_near_eef"
    return "pass", "observed_stationary_open_and_clear"


def truth(timeline, step, target, thresholds):
    if step < 10:
        return None
    window = [timeline[s]["objects"][target] for s in range(step - 10, step + 1)]
    for item in window:
        if item["robot_contact"] or not item["nonrobot_contact"]:
            return False
        if np.linalg.norm(item["linear_velocity_m_s"]) > thresholds["truth_linear_speed_max_m_s"]:
            return False
        if (
            np.linalg.norm(item["angular_velocity_rad_s"])
            > thresholds["truth_angular_speed_max_rad_s"]
        ):
            return False
    positions = [np.array(item["position_m"]) for item in window]
    return all(np.linalg.norm(a - b) <= 0.015 for a in positions for b in positions)


def owner(mask, xy, mapping):
    if xy is None:
        return None
    x, y = np.rint(xy).astype(int)
    return (
        mapping.get(int(mask[y, x])) if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] else None
    )


def summarize(records, arm):
    counts = Counter()
    reasons = Counter()
    for r in records:
        status = r[arm]
        counts[status] += 1
        reasons[r[arm + "_reason"]] += 1
        expected = r["truth"]
        counts[
            "truth_unknown"
            if expected is None
            else "truth_positive"
            if expected
            else "truth_negative"
        ] += 1
        if expected is not None:
            key = (
                ("unknown_positive" if expected else "unknown_negative")
                if status == "unknown"
                else ("true_positive" if expected else "false_positive")
                if status == "pass"
                else "false_negative"
                if expected
                else "true_negative"
            )
            counts[key] += 1
        if status == "pass" and not r["native_goal"]:
            counts["premature_full_goal_if_subcheck_misused"] += 1
    for key in (
        "pass",
        "fail",
        "unknown",
        "truth_positive",
        "truth_negative",
        "truth_unknown",
        "true_positive",
        "false_positive",
        "false_negative",
        "true_negative",
        "unknown_positive",
        "unknown_negative",
        "premature_full_goal_if_subcheck_misused",
    ):
        counts.setdefault(key, 0)
    return dict(
        **counts,
        total=len(records),
        coverage=(counts["pass"] + counts["fail"]) / len(records),
        positive_recall_including_unknown=counts["true_positive"] / counts["truth_positive"],
        reasons=dict(reasons),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = root / "runs/A_visual_acceptance_20261210_v2"
    pred_dir = root / "runs/A_visual_acceptance_20261210_predictions_v1"
    review = root / "runs/A_visual_acceptance_20261210_review_v1"
    plan = read(data / "plan.json")
    thresholds = plan["thresholds_fixed_before_predictions"]
    predictions = rows(pred_dir / "predictions.jsonl")
    predicted = {p["sample_id"]: p for p in predictions}
    assert len(predicted) == len(predictions)
    a_checks = rows(review / "paired_checks.jsonl")
    a_by_key = {(x["sample_id"], x["target_id_evaluation_only"]): x for x in a_checks}
    assert len(a_by_key) == len(a_checks)
    a_geometry = {x["sample_id"]: x for x in rows(review / "point_geometry.jsonl")}
    manifests = read(pred_dir / "metadata.json")["input_manifests"]
    input_fields = {
        "sample_id",
        "case_id",
        "step",
        "simulation_time_s",
        "image",
        "geometry",
        "pixel_sha256",
        "image_sha256",
        "eef_world_m",
        "gripper_qpos",
        "camera",
        "group",
    }
    results, frame_results, cases, hashes, seen, videos = [], [], [], {}, set(), []

    def record_hash(path):
        value = sha(path)
        hashes[str(path.relative_to(root))] = value
        return value

    for case in plan["cases"]:
        cid = case["case_id"]
        directory = data / cid
        source = root / case["source"]
        assert record_hash(source / "actions.jsonl") == case["actions_sha256"]
        assert record_hash(source / "config.json") == case["config_sha256"]
        old_actions, replay_actions = (
            rows(source / "actions.jsonl"),
            rows(directory / "actions.jsonl"),
        )
        assert old_actions == replay_actions
        timeline = rows(directory / "evaluation_only/timeline.jsonl")
        labels = rows(directory / "evaluation_only/labels.jsonl")
        metadata = read(directory / "evaluation_only/metadata.json")
        inputs = rows(directory / "inputs.jsonl")
        manifest_sha = record_hash(directory / "inputs.jsonl")
        manifest_values = [
            v for k, v in manifests.items() if k.replace("\\", "/").endswith(f"/{cid}/inputs.jsonl")
        ]
        assert manifest_values == [manifest_sha]
        n = len(old_actions)
        expected_steps = sorted(set(range(0, n + 1, plan["stride"])) | {n})
        assert [x["step"] for x in inputs] == expected_steps
        assert [x["step"] for x in timeline] == list(range(n + 1))
        assert len(labels) == len(inputs)
        for action in replay_actions:
            assert timeline[action["step"]]["native_success"] == action["native_success"]
        history = []
        mapping = {v: k for k, v in metadata["object_index"].items()}
        for row, label in zip(inputs, labels, strict=True):
            sid, step = row["sample_id"], row["step"]
            assert set(row) == input_fields and sid not in seen
            assert row["group"] == case["group"] and row["case_id"] == cid
            seen.add(sid)
            assert label == dict(sample_id=sid, **timeline[step])
            assert row["simulation_time_s"] == timeline[step]["simulation_time_s"]
            if step:
                assert row["eef_world_m"] == replay_actions[step - 1]["eef_world_m"]
            image_path, geometry_path = directory / row["image"], directory / row["geometry"]
            assert (
                image_path.parent == directory / "inputs"
                and geometry_path.parent == directory / "inputs"
            )
            image = np.asarray(Image.open(image_path).convert("RGB"))
            assert image.shape == (640, 640, 3)
            assert record_hash(image_path) == row["image_sha256"]
            assert hashlib.sha256(image.tobytes()).hexdigest() == row["pixel_sha256"]
            p = predicted[sid]
            assert p["pixel_sha256"] == row["pixel_sha256"] and p["step"] == step
            with np.load(geometry_path) as geometry:
                assert set(geometry.files) == {"depth", "intrinsic", "cam2world"}
                observation = observe(row, p, geometry, thresholds)
            record_hash(geometry_path)
            history.append(observation)
            parent, parent_reason = decide(history, thresholds, False)
            part, part_reason = decide(history, thresholds, True)
            with np.load(directory / f"evaluation_only/f{step:05d}_instances.npz") as masks:
                ownership = {
                    key: owner(masks["instances"], observation[key + "_xy"], mapping)
                    for key in ("parent", "part")
                }
            geometry_record = dict(
                sample_id=sid,
                parent_xy=ownership["parent"],
                part_xy=ownership["part"],
                parent_point_available=observation["parent"] is not None,
                part_point_available=observation["part"] is not None,
                parent_on_target=ownership["parent"] in metadata["target_ids"],
                part_on_target=ownership["part"] in metadata["target_ids"],
            )
            for key, value in geometry_record.items():
                assert value == a_geometry[sid][key], (sid, key)
            frame_results.append(
                dict(**geometry_record, case_id=cid, step=step, parent_count=observation["count"])
            )
            for target in metadata["target_ids"]:
                expected = truth(timeline, step, target, thresholds)
                index = next(i for i, g in enumerate(metadata["goals"]) if g[1] == target)
                native = timeline[step]["goal_values"][index]
                a = a_by_key[(sid, target)]
                assert (parent, part, expected, native) == (
                    a["parent_temporal"]["status"],
                    a["parent_and_part_temporal"]["status"],
                    a["truth_released_stationary"],
                    a["native_goal_now"],
                ), (sid, target)
                assert parent_reason == a["parent_temporal"]["reason"]
                assert part_reason == a["parent_and_part_temporal"]["reason"]
                assert a["full_goal_parent_status"] == a["full_goal_part_status"] == "unknown"
                results.append(
                    dict(
                        sample_id=sid,
                        case_id=cid,
                        step=step,
                        target_id=target,
                        truth=expected,
                        native_goal=native,
                        parent=parent,
                        part=part,
                        parent_reason=parent_reason,
                        part_reason=part_reason,
                    )
                )
        subset = [x for x in results if x["case_id"] == cid]
        report = read(directory / "replay_report.json")
        original = read(source / "result.json")
        initial_hashes = []
        for initial in (source / "initial_vla.png", directory / "initial_vla.png"):
            rgb = np.asarray(Image.open(initial).convert("RGB"))
            assert rgb.shape == (256, 256, 3)
            pixel_hash = hashlib.sha256(rgb.tobytes()).hexdigest()
            assert pixel_hash == original["initial_pixel_sha256"]
            record_hash(initial)
            initial_hashes.append(pixel_hash)
        cases.append(
            dict(
                case_id=cid,
                frames=len(inputs),
                target_checks=len(subset),
                steps=n,
                group=case["group"],
                parent=summarize(subset, "parent"),
                part=summarize(subset, "part"),
                final_native_success=timeline[-1]["native_success"],
                final_targets={
                    target: timeline[-1]["objects"][target] for target in metadata["target_ids"]
                },
                raw_actions_equal=True,
                initial_state_source_sha256=original["initial_state_sha256"],
                initial_rgb_source_sha256=original["initial_pixel_sha256"],
                initial_256px_source_replay_pixel_sha256=initial_hashes,
                replay_initial_pixels_match=report["initial_pixels_match"],
                replay_initial_state_matches=report["initial_state_matches"],
                replay_report_eef_error_m=report["max_eef_error_m"],
                source_replay_actions_eef_max_error_m=max(
                    float(np.linalg.norm(np.array(a["eef_world_m"]) - b["eef_world_m"]))
                    for a, b in zip(old_actions, replay_actions, strict=True)
                ),
                irregular_terminal_steps=[s for s in expected_steps if s % 5],
            )
        )
        video = review / f"{cid}_checks_4fps.mp4"
        cap, decoded = cv2.VideoCapture(str(video)), 0
        while True:
            ok, _ = cap.read()
            if not ok:
                break
            decoded += 1
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.release()
        assert decoded == len(inputs)
        videos.append(dict(file=video.name, decoded_frames=decoded, fps=fps))
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix in {".json", ".jsonl"}:
                record_hash(path)
    assert seen == set(predicted) and len(results) == len(a_checks) == 229
    assert len(frame_results) == len(predictions) == 174
    a_summary = read(review / "summary.json")
    parent, part = summarize(results, "parent"), summarize(results, "part")
    for arm, values in (("parent", parent), ("parent_and_part", part)):
        for key, value in values.items():
            if key != "reasons":
                assert value == a_summary[arm][key], (arm, key)
    latency = {
        key: dict(
            sum_s=sum(p[key] for p in predictions),
            p50_s=float(np.median([p[key] for p in predictions])),
            p95_s=float(np.quantile([p[key] for p in predictions], 0.95)),
        )
        for key in ("detector_s", "part_increment_s", "total_s")
    }
    assert latency == a_summary["latency"]
    for weight, key in (
        (root / "runs/A_parent_candidates_20261209_v1/yolo11m.pt", "detector_sha256"),
        (root / "runs/A_part_point_refiner_clean_20261209_v1/best.pt", "head_sha256"),
    ):
        assert record_hash(weight) == read(pred_dir / "metadata.json")[key]
    source_comparison = []
    for name in ("collect", "predict", "score", "rules", "tests", "finalize"):
        current = root / f"deployment/local_rua/offline/visual_acceptance_{name}.py"
        final = review / f"source_final/visual_acceptance_{name}.py"
        assert current.read_bytes() == final.read_bytes()
        record_hash(current)
        source_comparison.append(dict(file=current.name, current_equals_final=True))
    for archived, name in (
        (data / "collector_source.py", "collect"),
        (pred_dir / "predictor_source.py", "predict"),
        (review / "scorer_source.py", "score"),
    ):
        current = root / f"deployment/local_rua/offline/visual_acceptance_{name}.py"
        equal_ast = ast.dump(ast.parse(archived.read_bytes())) == ast.dump(
            ast.parse(current.read_bytes())
        )
        assert equal_ast
        source_comparison.append(dict(file=archived.name, archived_ast_equals_current=True))
    for directory in (data, pred_dir, review):
        for path in directory.iterdir():
            if path.is_file():
                record_hash(path)
    for path in (
        root / "deployment/hybrid/simulation.py",
        root / "deployment/local_rua/runtime/current_vision_service.py",
        root / "deployment/training/part_point_refiner.py",
    ):
        record_hash(path)
    report = dict(
        time_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        frames=len(frame_results),
        target_checks=len(results),
        cases=cases,
        groups=sorted({c["group"] for c in cases}),
        parent=parent,
        part=part,
        paired_transitions=dict(Counter(f"{x['parent']}->{x['part']}" for x in results)),
        full_goal=dict(
            parent_pass=0,
            part_pass=0,
            parent_unknown=229,
            part_unknown=229,
            implemented_completion_backend=False,
        ),
        geometry=dict(
            available_parent=sum(x["parent_point_available"] for x in frame_results),
            available_part=sum(x["part_point_available"] for x in frame_results),
            parent_on_target=sum(x["parent_on_target"] for x in frame_results),
            part_on_target=sum(x["part_on_target"] for x in frame_results),
            parent_misses=[
                x
                for x in frame_results
                if x["parent_point_available"] and not x["parent_on_target"]
            ],
            no_part_specific_truth=True,
        ),
        latency=latency,
        videos=videos,
        source_comparison=source_comparison,
        interface_checks=dict(
            input_allowlist=sorted(input_fields),
            geometry_allowlist=["depth", "intrinsic", "cam2world"],
            all_manifest_and_rgb_hashes_match=True,
            labels_equal_timeline=True,
            predicted_sample_set_exact=True,
        ),
        limitations=[
            "No new simulation/model/training. Physical-state hash needs original state bytes.",
            "Initial replay RGB check refers to 256px observations, not the sampled 640px RGB.",
            "Full-goal unknown is hardcoded; a conservative guard, not a completion classifier.",
            "Depth/calibration have no pre-inference digest; B hashes current files.",
            "Threshold precedence is consistent with files, without an external freeze receipt.",
            "Contacts are boundary samples, without support normals/forces or expert labels.",
            "Multi-target results reuse scene evidence; no target-conditioned identity backend.",
            "Two development task groups; correlated frames and shared single-task routes.",
        ],
    )
    save(out / "review.json", report)
    save(out / "source_hashes.json", hashes)
    for name, content in (
        ("independent_checks.jsonl", results),
        ("frame_checks.jsonl", frame_results),
    ):
        (out / name).write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in content), encoding="utf-8"
        )
    save(
        out / "counterexamples.json",
        [x for x in results if x["parent"] == "pass" and not x["native_goal"]],
    )
    save(
        out / "verification.json",
        dict(
            audit_script_sha256=sha(Path(__file__)),
            completed=True,
            model_calls=0,
            simulation_calls=0,
            training_calls=0,
            gpu_calls=0,
            a_files_mutated=False,
        ),
    )
    print(
        json.dumps(
            dict(frames=len(frame_results), checks=len(results), parent=parent, part=part),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
