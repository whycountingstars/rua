import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path[:0] = [
    str(ROOT / "deployment/local_rua/runtime"),
    str(ROOT / "deployment/local_rua/evaluation"),
    str(ROOT / "deployment/local_rua/offline"),
]
from model_wait_ledger import ModelWaitLedger  # noqa: E402
from planner_client import PlannerClient, parse_json  # noqa: E402
from visual_acceptance_binding import load_frame  # noqa: E402

CASES = ["single_direct", "single_center", "single_part", "multi_staged"]
PARTS = ["identity", "relation", "released", "stationary"]
PROMPT = """Check desired manipulation states using three past RGB images in chronological order.
The desired goals are NOT evidence. Use only visible evidence and supplied robot proprioception.
For each goal classify identity (specified object unambiguously identified), relation (specified
destination relation currently holds), released (object is no longer held or touched by robot),
stationary (object remained stationary in world throughout the supplied observations).
Each component must be pass, fail, or unknown. Return unknown for unclear identity, occlusion,
inadequate temporal evidence, unobservable contact, or uncertain support. Gripper opening alone
does not prove release. A target held over a destination does not prove completed placement.
For stationary, a fixed camera projection alone is insufficient if depth motion is ambiguous.
Do not infer hidden history or future. Return JSON only, no markdown:
{"goals":[{"id":"g1","identity":"unknown","relation":"unknown","released":"unknown",
"stationary":"unknown","reason":"brief visual evidence"}]}.
One row for each supplied goal, in the same order. Do not add other keys or simulator identifiers.
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def goals(case):
    if case == "multi_staged":
        return [
            dict(id="g1", target="white porcelain mug", relation="on", reference="left plate"),
            dict(id="g2", target="yellow and white mug", relation="on", reference="right plate"),
        ]
    return [
        dict(
            id="g1",
            target="yellow and white mug",
            relation="to the right of",
            reference="desk caddy",
        )
    ]


def validate(value, expected):
    if not isinstance(value, dict) or set(value) != {"goals"}:
        raise ValueError("invalid_response_object")
    rows = value["goals"]
    if not isinstance(rows, list) or [r.get("id") for r in rows] != [g["id"] for g in expected]:
        raise ValueError("invalid_goal_ids")
    for row in rows:
        if set(row) != {"id", *PARTS, "reason"}:
            raise ValueError("invalid_goal_fields")
        if any(row[key] not in {"pass", "fail", "unknown"} for key in PARTS):
            raise ValueError("invalid_component_status")
        if not isinstance(row["reason"], str):
            raise ValueError("invalid_reason")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--recover", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    data = ROOT / "runs/A_visual_acceptance_20261211_composite_v1"
    calls, input_sources = [], {}
    for case in CASES:
        manifest = data / case / "inputs.jsonl"
        input_sources[str(manifest.relative_to(ROOT))] = sha(manifest)
        rows = [json.loads(line) for line in manifest.read_text("utf-8").splitlines() if line]
        last = rows[-1]["step"]
        for fraction in [0.5, 1.0]:
            end = max(index for index, row in enumerate(rows) if row["step"] <= last * fraction)
            selected = rows[max(0, end - 2) : end + 1]
            calls.append(
                dict(
                    call_id=f"{case}_{int(fraction * 100)}pct",
                    case=case,
                    sample_id=rows[end]["sample_id"],
                    step=rows[end]["step"],
                    inputs=selected,
                    goals=goals(case),
                )
            )
    ledger = ModelWaitLedger(args.out / "model_wait.jsonl", episode_id=args.out.name)
    client = PlannerClient(args.out / "requests", ledger, max_calls=8, timeout_s=60)
    save(
        args.out / "plan.json",
        dict(
            schema="rua.visual_baseline.development_probe.v1",
            selection="last_three_available_past_frames_at_50_and_100_percent_of_each_old_route",
            development_only=True,
            selection_uses_scoring_truth=False,
            model=client.model,
            system_prompt=PROMPT,
            max_requests=8,
            max_output_tokens=450,
            retries=0,
            calls=calls,
            input_source_hashes=input_sources,
            source_sha256=sha(Path(__file__)),
            context="single_fixed_camera_temporal_views_not_simultaneous_multiview",
            comparison_scope="strong_baseline_feasibility_not_original_paper_reproduction",
            full_state_is_component_conjunction=True,
            known_limits="three_frames_do_not_directly_measure_support_force_or_all_intermediate_contacts",
            recovered_package=str(args.recover) if args.recover else None,
        ),
    )
    (args.out / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    outputs, consecutive_errors = [], 0
    started = time.monotonic()
    recovered_calls = 0
    old_plan = json.loads((args.recover / "plan.json").read_text("utf-8")) if args.recover else None
    if old_plan is not None:
        assert old_plan["calls"] == calls
        assert old_plan["system_prompt"] == PROMPT and old_plan["model"] == client.model
        assert old_plan["input_source_hashes"] == input_sources
    for index, call in enumerate(calls):
        beginning = time.monotonic()
        result = dict(
            call_id=call["call_id"],
            sample_id=call["sample_id"],
            case=call["case"],
            step=call["step"],
            status="not_attempted_after_repeated_error",
            goals=[
                dict(id=g["id"], **dict.fromkeys(PARTS, "unknown"), reason="request_not_completed")
                for g in call["goals"]
            ],
        )
        old_response = (
            args.recover / "requests" / f"visual_verifier_{index + 1:03d}_response.json"
            if args.recover
            else None
        )
        if old_response is not None and old_response.exists():
            response = json.loads(old_response.read_text("utf-8"))
            result["goals"] = validate(
                parse_json(response["choices"][0]["message"]["content"]), call["goals"]
            )
            result.update(
                status="recovered_saved_response",
                response_sha256=sha(old_response),
                recovered_from=str(old_response),
            )
            recovered_calls += 1
            outputs.append(result)
            save(args.out / "predictions.json", outputs)
            print(json.dumps(result), flush=True)
            continue
        if consecutive_errors < 2:
            try:
                images = [
                    load_frame(data / call["case"], row, expected_sample_id=row["sample_id"])[0]
                    for row in call["inputs"]
                ]
                text = json.dumps(
                    dict(
                        goals=call["goals"],
                        observations=[
                            dict(
                                relative_time_s=row["simulation_time_s"]
                                - call["inputs"][-1]["simulation_time_s"],
                                gripper_qpos=row["gripper_qpos"],
                                eef_world_m=row["eef_world_m"],
                            )
                            for row in call["inputs"]
                        ],
                    )
                )
                prediction = client.ask(PROMPT, text, images, component="vision", max_tokens=450)
                result["goals"] = validate(prediction, call["goals"])
                result["status"] = "ok"
                consecutive_errors = 0
            except Exception as exc:
                result.update(status="error", error_type=type(exc).__name__)
                consecutive_errors += 1
        result["elapsed_s"] = time.monotonic() - beginning
        outputs.append(result)
        save(args.out / "predictions.json", outputs)
        print(json.dumps(result), flush=True)
    save(
        args.out / "receipt.json",
        dict(
            scheduled_calls=len(calls),
            actual_api_calls=client.calls,
            recovered_api_calls=recovered_calls,
            recovered_wait_ledger_unavailable=recovered_calls > 0,
            elapsed_s=time.monotonic() - started,
            accounting=ledger.summary(),
            source_inputs_unchanged=all(
                sha(ROOT / key) == value for key, value in input_sources.items()
            ),
        ),
    )


if __name__ == "__main__":
    main()
