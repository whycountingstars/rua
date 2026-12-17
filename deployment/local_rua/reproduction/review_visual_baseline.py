import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]
sys.path[:0] = [str(ROOT / "deployment/local_rua/runtime"), str(Path(__file__).parent)]
from planner_client import normalized_usage, parse_json  # noqa: E402
from probe_visual_baseline import PARTS, PROMPT, validate  # noqa: E402


def read(path):
    return json.loads(path.read_text("utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def combined_status(row):
    if row["identity"] == "unknown":
        return "unknown"
    if any(row[key] == "fail" for key in PARTS):
        return "fail"
    return "pass" if all(row[key] == "pass" for key in PARTS) else "unknown"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    package = args.package
    plan, predictions, receipt = [
        read(package / name) for name in ["plan.json", "predictions.json", "receipt.json"]
    ]
    labels_path = (
        ROOT
        / "runs/A_visual_acceptance_20261211_composite_v1/evaluation_only/composite_checks.jsonl"
    )
    labels = [json.loads(line) for line in labels_path.read_text("utf-8").splitlines() if line]
    label_map = {(r["sample_id"], r["target_id_evaluation_only"]): r for r in labels}
    scheduled = {c["call_id"]: c for c in plan["calls"]}
    assert len(predictions) == len(scheduled) == 8
    assert [r["call_id"] for r in predictions] == [c["call_id"] for c in plan["calls"]]
    assert plan["system_prompt"] == PROMPT
    assert all(sha(ROOT / key) == value for key, value in plan["input_source_hashes"].items())
    total_usage, checks, hashes = Counter(), [], {}
    response_index, recovered_upper = 0, 0.0
    first_outputs = read(Path(plan["recovered_package"]) / "predictions.json")
    for prediction in predictions:
        call = scheduled[prediction["call_id"]]
        if prediction["status"] == "recovered_saved_response":
            response_path = Path(prediction["recovered_from"])
            assert sha(response_path) == prediction["response_sha256"]
            recovered_upper += next(
                p["elapsed_s"] for p in first_outputs if p["call_id"] == prediction["call_id"]
            )
        else:
            response_index += 1
            response_path = package / "requests" / f"vision_{response_index:03d}_response.json"
        response = read(response_path)
        assert response["model"] == plan["model"]
        assert response["choices"][0]["finish_reason"] == "stop"
        assert (
            validate(parse_json(response["choices"][0]["message"]["content"]), call["goals"])
            == prediction["goals"]
        )
        request_path = response_path.with_name(response_path.name.replace("_response", "_request"))
        request = read(request_path)
        assert request["system"] == PROMPT and request["model"] == plan["model"]
        request_text = json.loads(request["text"])
        assert set(request_text) == {"goals", "observations"}
        assert request_text["goals"] == call["goals"]
        assert len(request["images"]) == len(call["inputs"]) == 3
        for image, original in zip(request["images"], call["inputs"], strict=True):
            pixels = np.asarray(Image.open(request_path.parent / image).convert("RGB"))
            assert hashlib.sha256(pixels.tobytes()).hexdigest() == original["pixel_sha256"]
        for key, value in normalized_usage(response["usage"]).items():
            assert isinstance(value, int) and value >= 0
            total_usage[key] += value
        hashes[str(response_path)] = sha(response_path)
        hashes[str(request_path)] = sha(request_path)
        for goal_index, row in enumerate(prediction["goals"]):
            target = (
                ["porcelain_mug_1", "white_yellow_mug_1"][goal_index]
                if prediction["case"] == "multi_staged"
                else "white_yellow_mug_1"
            )
            label = label_map[(prediction["sample_id"], target)]
            truth = label["composite_diagnostic"]["status"]
            status = combined_status(row)
            checks.append(
                dict(
                    call_id=prediction["call_id"],
                    sample_id=prediction["sample_id"],
                    target_id_evaluation_only=target,
                    prediction=row,
                    full_status=status,
                    composite_diagnostic_truth=truth,
                    official_relation_now=label["native_relation_now"],
                    full_false_pass=status == "pass" and truth == "fail",
                    note="relation_component_not_scored_as_native_on_predicate",
                )
            )
    assert response_index == receipt["actual_api_calls"] == 6
    counts = Counter(r["full_status"] for r in checks)
    truths = Counter(r["composite_diagnostic_truth"] for r in checks)
    known_wait = receipt["accounting"]["model_wait_s"]
    summary = dict(
        scheduled_requests=8,
        actual_api_responses_including_recovered=len(hashes) // 2,
        target_checks=len(checks),
        status_counts={s: counts[s] for s in ["pass", "fail", "unknown"]},
        composite_truth_counts={s: truths[s] for s in ["pass", "fail", "unknown"]},
        false_passes=sum(r["full_false_pass"] for r in checks),
        true_passes=sum(
            r["full_status"] == "pass" and r["composite_diagnostic_truth"] == "pass" for r in checks
        ),
        nonunknown_coverage=(counts["pass"] + counts["fail"]) / len(checks),
        component_counts={
            key: dict(Counter(c["prediction"][key] for c in checks)) for key in PARTS
        },
        token_usage=dict(total_usage),
        complete_model_wait_exact_s=None,
        known_model_wait_s_for_six_new_calls=known_wait,
        two_recovered_call_wait_exact_s=None,
        all_eight_model_wait_bounds_s=[known_wait, known_wait + recovered_upper],
        limits=[
            "ten_development_checks_two_related_task_groups_not_independent_benchmark_trials",
            "two_positive_checks_same_historical_white_mug",
            "composite_truth_has_no_expert_support_force_annotation",
            "single_view_rgb_temporal_input_cannot_directly_certify_depth_contact_or_support",
            "identity_component_has_no_independent_instance_point_annotation",
            "natural_language_right_of_caddy_is_broader_than_official_on_region",
            "old_local_full_goal_is_unimplemented_placeholder_not_a_measured_baseline",
        ],
        labels_sha256=sha(labels_path),
        response_request_hashes=hashes,
    )
    save(package / "scored_checks.json", checks)
    save(package / "review.json", summary)
    (package / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k: v for k, v in summary.items() if k != "response_request_hashes"}))


if __name__ == "__main__":
    main()
