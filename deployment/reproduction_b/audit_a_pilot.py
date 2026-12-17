import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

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


def normalized_usage(value):
    return dict(
        input_tokens=value["prompt_tokens"],
        output_tokens=value["completion_tokens"],
        total_tokens=value["total_tokens"],
        cached_input_tokens=value["prompt_tokens_details"]["cached_tokens"],
        reasoning_tokens=value["completion_tokens_details"]["reasoning_tokens"],
    )


def composite(timeline, step, target, goal_index):
    if step < 10:
        return "unknown"
    window = [timeline[s] for s in range(step - 10, step + 1)]
    objects = [r["objects"][target] for r in window]
    positions = [np.array(o["position_m"]) for o in objects]
    valid = (
        all(r["goal_values"][goal_index] for r in window)
        and not any(o["robot_contact"] for o in objects)
        and all(o["nonrobot_contact"] for o in objects)
        and all(np.linalg.norm(o["linear_velocity_m_s"]) <= 0.02 for o in objects)
        and all(np.linalg.norm(o["angular_velocity_rad_s"]) <= 0.2 for o in objects)
        and max(np.linalg.norm(a - b) for a in positions for b in positions) <= 0.015
    )
    return "pass" if valid else "fail"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    package = root / "runs/A_repro_20261211_visual_baseline_v2"
    prior = root / "runs/A_repro_20261211_visual_baseline_v1"
    plan, old_plan = read(package / "plan.json"), read(prior / "plan.json")
    predictions = read(package / "predictions.json")
    a_summary = read(package / "review.json")
    assert plan["calls"] == old_plan["calls"]
    assert plan["system_prompt"] == old_plan["system_prompt"]
    assert plan["model"] == old_plan["model"]
    assert plan["input_source_hashes"] == old_plan["input_source_hashes"]
    assert len(plan["calls"]) == len(predictions) == 8
    assert len(list(prior.glob("requests/*_response.json"))) == 2
    assert len(list(package.glob("requests/*_response.json"))) == 6
    assert not (prior / "model_wait.jsonl").exists() or not rows(prior / "model_wait.jsonl")
    parts = ("identity", "relation", "released", "stationary")
    usage, recovered_usage, independent, requests, hashes = Counter(), Counter(), [], [], {}
    old_results = {r["call_id"]: r for r in read(prior / "predictions.json")}
    new_index, recovered_count, recovered_upper, image_count = 0, 0, 0.0, 0
    for call, prediction in zip(plan["calls"], predictions, strict=True):
        assert call["call_id"] == prediction["call_id"]
        assert call["sample_id"] == prediction["sample_id"]
        assert call["step"] == prediction["step"] and call["case"] == prediction["case"]
        inputs_path = (
            root / "runs/A_visual_acceptance_20261211_composite_v1" / call["case"] / "inputs.jsonl"
        )
        inputs = rows(inputs_path)
        fraction = 0.5 if call["call_id"].endswith("50pct") else 1.0
        index = max(i for i, r in enumerate(inputs) if r["step"] <= inputs[-1]["step"] * fraction)
        assert call["inputs"] == inputs[max(0, index - 2) : index + 1]
        if prediction["status"] == "recovered_saved_response":
            response_path = root / prediction["recovered_from"]
            assert response_path.is_relative_to(prior)
            assert sha(response_path) == prediction["response_sha256"]
            assert old_results[call["call_id"]]["status"] == "error"
            recovered_upper += old_results[call["call_id"]]["elapsed_s"]
            recovered_count += 1
        else:
            assert prediction["status"] == "ok"
            new_index += 1
            response_path = package / "requests" / f"vision_{new_index:03d}_response.json"
        request_path = response_path.with_name(response_path.name.replace("_response", "_request"))
        response, request = read(response_path), read(request_path)
        assert response["model"] == request["model"] == plan["model"]
        assert response["choices"][0]["finish_reason"] == "stop"
        content = json.loads(response["choices"][0]["message"]["content"])
        assert set(content) == {"goals"} and content["goals"] == prediction["goals"]
        assert request["system"] == plan["system_prompt"]
        assert request["max_tokens"] == plan["max_output_tokens"] == 450
        assert request["temperature"] == 0
        text = json.loads(request["text"])
        assert set(text) == {"goals", "observations"} and text["goals"] == call["goals"]
        expected_obs = [
            dict(
                relative_time_s=r["simulation_time_s"] - call["inputs"][-1]["simulation_time_s"],
                gripper_qpos=r["gripper_qpos"],
                eef_world_m=r["eef_world_m"],
            )
            for r in call["inputs"]
        ]
        assert text["observations"] == expected_obs
        assert len(request["images"]) == len(call["inputs"]) == 3
        for image_file, original in zip(request["images"], call["inputs"], strict=True):
            image_path = request_path.parent / image_file
            rgb = np.array(Image.open(image_path).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == original["pixel_sha256"]
            image_count += 1
            hashes[str(image_path.relative_to(root))] = sha(image_path)
        normalized = normalized_usage(response["usage"])
        assert (
            normalized["input_tokens"] + normalized["output_tokens"] == normalized["total_tokens"]
        )
        usage.update(normalized)
        if prediction["status"] == "recovered_saved_response":
            recovered_usage.update(normalized)
        hashes[str(response_path.relative_to(root))] = sha(response_path)
        hashes[str(request_path.relative_to(root))] = sha(request_path)
        requests.append(
            dict(
                call_id=call["call_id"],
                response_file=str(response_path.relative_to(root)),
                usage=normalized,
            )
        )
        timeline_dir = root / "runs/A_visual_acceptance_20261210_v2" / call["case"]
        timeline = rows(timeline_dir / "evaluation_only/timeline.jsonl")
        metadata = read(timeline_dir / "evaluation_only/metadata.json")
        targets = metadata["target_ids"]
        for row, target, goal in zip(prediction["goals"], targets, call["goals"], strict=True):
            assert row["id"] == goal["id"]
            assert set(row) == {"id", *parts, "reason"}
            assert all(row[k] in {"pass", "fail", "unknown"} for k in parts)
            status = (
                "unknown"
                if row["identity"] == "unknown"
                else (
                    "fail"
                    if "fail" in [row[k] for k in parts]
                    else "pass"
                    if all(row[k] == "pass" for k in parts)
                    else "unknown"
                )
            )
            goal_index = next(i for i, g in enumerate(metadata["goals"]) if g[1] == target)
            truth = composite(timeline, call["step"], target, goal_index)
            independent.append(
                dict(
                    call_id=call["call_id"],
                    sample_id=call["sample_id"],
                    target_id=target,
                    components={k: row[k] for k in parts},
                    status=status,
                    composite_truth=truth,
                    native_relation=timeline[call["step"]]["goal_values"][goal_index],
                )
            )
    ledger = rows(package / "model_wait.jsonl")
    assert len(ledger) == new_index == 6 and recovered_count == 2
    known_wait = 0.0
    ledger_usage = Counter()
    last_finish = 0.0
    for i, row in enumerate(ledger):
        assert row["request_id"] == f"vision_{i + 1:03d}"
        assert row["component"] == "vision" and row["status"] == "ok"
        assert row["submitted_s"] >= last_finish
        last_finish = row["finished_s"]
        known_wait += row["finished_s"] - row["submitted_s"]
        for k in usage:
            ledger_usage[k] += row["usage"][k]
    assert usage == ledger_usage + recovered_usage
    assert dict(usage) == a_summary["token_usage"]
    assert a_summary["complete_model_wait_exact_s"] is None
    assert a_summary["two_recovered_call_wait_exact_s"] is None
    assert np.isclose(a_summary["known_model_wait_s_for_six_new_calls"], known_wait)
    assert np.allclose(
        a_summary["all_eight_model_wait_bounds_s"], [known_wait, known_wait + recovered_upper]
    )
    counts, truth_counts = (
        Counter(r["status"] for r in independent),
        Counter(r["composite_truth"] for r in independent),
    )
    assert {k: counts[k] for k in ("pass", "fail", "unknown")} == a_summary["status_counts"]
    assert {k: truth_counts[k] for k in ("pass", "fail", "unknown")} == a_summary[
        "composite_truth_counts"
    ]
    a_scored = read(package / "scored_checks.json")
    for own, their in zip(independent, a_scored, strict=True):
        assert own["target_id"] == their["target_id_evaluation_only"]
        assert own["status"] == their["full_status"]
        assert own["composite_truth"] == their["composite_diagnostic_truth"]
    assert len(independent) == 10 and image_count == 24
    scene = root / "runs/A_repro_20261211_scenes_v1"
    scene_plan, scene_summary = read(scene / "plan.json"), read(scene / "review.json")
    scene_reports = []
    for case in scene_plan["cases"]:
        directory = scene / f"{case['suite']}_t{case['task']}"
        rendered = read(directory / "result.json")["frames"]
        frames = []
        for frame in rendered:
            d = directory / frame["directory"]
            manifest = read(d / "input.json")
            rgb = np.asarray(Image.open(d / "inputs/rgb.png").convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == frame["pixel_sha256"]
            assert sha(d / "input.json") == frame["input_manifest_sha256"]
            truth = read(d / "evaluation_only/truth.json")
            state = np.load(d / "evaluation_only/settled_state.npy", allow_pickle=False)
            frames.append((frame, manifest, truth, state))
        regular = [x for x in frames if not x[0]["repeat"]]
        repeat = [x for x in frames if x[0]["repeat"]]
        assert len(regular) == 3 and len(repeat) == 1
        assert [x[0]["initial_index"] for x in regular] == [0, 1, 2]
        assert regular[0][0]["pixel_sha256"] == repeat[0][0]["pixel_sha256"]
        np.testing.assert_array_equal(regular[0][3], repeat[0][3])
        assert all(x[2]["settled_native_success"] is False for x in regular)
        pairs = []
        for a, b in ((0, 1), (0, 2), (1, 2)):
            first, second = regular[a][2]["object_poses"], regular[b][2]["object_poses"]
            displacement = max(
                float(
                    np.linalg.norm(
                        np.asarray(first[name]["position_m"]) - second[name]["position_m"]
                    )
                )
                for name in first
            )
            pairs.append(
                dict(indices=[a, b], max_translation_m=displacement, distinct=displacement >= 0.01)
            )
        ref = next(
            r
            for r in scene_summary["task_reports"]
            if r["suite"] == case["suite"] and r["task"] == case["task"]
        )
        for actual, expected in zip(pairs, ref["pairs"], strict=True):
            assert np.isclose(actual["max_translation_m"], expected["max_object_translation_m"])
            assert actual["distinct"] == expected["distinct_at_frozen_translation_threshold"]
        scene_reports.append(
            dict(**case, pairs=pairs, all_three_distinct=all(p["distinct"] for p in pairs))
        )
    assert len(scene_reports) == 7 and sum(r["all_three_distinct"] for r in scene_reports) == 6
    for path, expected in plan["input_source_hashes"].items():
        assert sha(root / path) == expected
    save(
        out / "review.json",
        dict(
            requests=8,
            recovered=2,
            new_requests=6,
            input_images=image_count,
            target_checks=10,
            status_counts=dict(counts),
            composite_truth_counts=dict(truth_counts),
            component_counts={
                k: dict(Counter(r["components"][k] for r in independent)) for k in parts
            },
            token_usage=dict(usage),
            recovered_usage=dict(recovered_usage),
            known_wait_s=known_wait,
            full_exact_wait_s=None,
            recovered_exact_wait_s=None,
            full_wait_bounds_s=[known_wait, known_wait + recovered_upper],
            sampled_truth_positive_outputs=[
                r["status"] for r in independent if r["composite_truth"] == "pass"
            ],
            scenes=scene_reports,
            pairwise_distinct_task_count=6,
            raw_response_recovery_and_request_inputs_match=True,
            limitation=(
                "Development feasibility only; no independent identity labels "
                "or comparable complete local baseline."
            ),
            new_model_calls=0,
            new_simulation_calls=0,
            gpu_calls=0,
        ),
    )
    save(out / "independent_checks.json", independent)
    save(out / "request_usage.json", requests)
    save(out / "hashes.json", hashes)
    print(
        json.dumps(
            dict(
                requests=8,
                checks=10,
                counts=dict(counts),
                usage=dict(usage),
                full_wait_bounds=[known_wait, known_wait + recovered_upper],
                scene_tasks=7,
                three_distinct=6,
            )
        )
    )


if __name__ == "__main__":
    main()
