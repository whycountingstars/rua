import argparse
import ast
import hashlib
import json
import math
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image

from deployment.local_rua.evaluation.model_wait_ledger import load_calls, summarize_calls


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_equal(actual, expected):
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            assert_equal(actual[key], expected[key])
    elif type(expected) in (float, int) and type(actual) in (float, int):
        assert math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-8), (actual, expected)
    else:
        assert actual == expected, (actual, expected)


def normalize_usage(usage):
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    outputs = usage.get("completion_tokens_details") or usage.get("output_tokens_details") or {}
    values = {
        "input_tokens": usage.get("prompt_tokens", usage.get("input_tokens")),
        "output_tokens": usage.get("completion_tokens", usage.get("output_tokens")),
        "cached_input_tokens": details.get("cached_tokens"),
        "reasoning_tokens": outputs.get("reasoning_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }
    if values["total_tokens"] is None and all(
        values[key] is not None for key in ("input_tokens", "output_tokens")
    ):
        values["total_tokens"] = values["input_tokens"] + values["output_tokens"]
    return values


def audit(run):
    result = load(run / "result.json")
    config = load(run / "config.json")
    calls = load_calls(run / "model_wait.jsonl")
    accounting = summarize_calls(calls)
    assert_equal(accounting, result["accounting"])
    assert all(call["episode_id"] == run.name for call in calls)
    assert all(config[key] == result[key] for key in ("suite", "task", "seed", "mode"))
    events = rows(run / "events.jsonl")
    actions = rows(run / "actions.jsonl")
    assert events[-1]["event"] == "episode_finished"
    assert_equal(events[-1]["result"], result)
    assert [action["step"] for action in actions] == list(range(1, result["steps"] + 1))
    for action in actions:
        assert len(action["action"]) == 7
        assert all(math.isfinite(x) for x in action["action"])
        assert len(action["eef_world_m"]) == 3
        assert all(math.isfinite(x) for x in action["eef_world_m"])
    assert all(
        a["monotonic_s"] <= b["monotonic_s"] for a, b in zip(events[:-1], events[1:], strict=True)
    )
    assert actions[-1]["native_success"] == result["ever_native_success"]
    vla_calls = {row["request_id"]: row for row in calls if row["component"] == "vla"}
    chunks = [event for event in events if event["event"] == "vla_chunk"]
    assert len(vla_calls) == result["vla_calls"]
    assert {row["request_id"] for row in chunks} == set(vla_calls)
    for chunk in chunks:
        call = vla_calls[chunk["request_id"]]
        assert math.isclose(chunk["rpc_s"], call["finished_s"] - call["submitted_s"], abs_tol=1e-8)
        assert chunk["monotonic_s"] >= call["finished_s"]
    assert sum(chunk["executed"] for chunk in chunks) == sum(
        row["owner"] == "vla" for row in actions
    )

    request_paths = list(run.glob("**/*_request.json"))
    requests = {path.name.removesuffix("_request.json"): path for path in request_paths}
    assert len(requests) == len(request_paths), "Request ID reused in multiple client directories"
    applicable_calls = {row["request_id"]: row for row in calls if row["usage_applicable"]}
    assert set(requests) == set(applicable_calls)
    receipts = []
    for request_id, call in applicable_calls.items():
        path = requests[request_id]
        response_path = path.with_name(request_id + "_response.json")
        request = load(path)
        response = load(response_path)
        assert response["model"] == call["model"] == request["model"]
        normalized = normalize_usage(response["usage"])
        assert all(call["usage"][key] == value for key, value in normalized.items())
        image_paths = request["images"]
        for filename in image_paths:
            with Image.open(path.parent / filename) as image:
                image.verify()
        receipts.append(
            {
                "request_id": request_id,
                "component": call["component"],
                "request_sha256": sha(path),
                "response_sha256": sha(response_path),
                "raw_usage_matches": True,
                "saved_input_images": image_paths,
            }
        )

    with Image.open(run / "initial_vla.png") as image:
        initial = np.asarray(image.convert("RGB"))
    initial_sha = hashlib.sha256(initial.tobytes()).hexdigest()
    assert initial_sha == result["initial_pixel_sha256"]
    with imageio.get_reader(str(run / "episode.mp4")) as video:
        frame_count = sum(1 for _ in video)
    if not config["approach"]:
        assert frame_count == 1 + result["steps"] // 5
    for name in ("final_vla.png", "final_wrist.png"):
        with Image.open(run / name) as image:
            image.verify()

    archived = run / "source"
    source_hashes = {path.name: sha(path) for path in archived.glob("*.py")}
    pipeline = (archived / "online_pipeline.py").read_text(encoding="utf-8")
    tree = ast.parse(pipeline)
    native_refs = sorted(
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and ast.unparse(node) == "self.sim.success"
    )
    planner_source = (archived / "planner_client.py").read_text(encoding="utf-8")
    usage_totals = accounting["tokens"]
    vla_waits = [row["finished_s"] - row["submitted_s"] for row in vla_calls.values()]
    first_success = next((row["step"] for row in actions if row["native_success"]), None)
    return {
        "run": str(run),
        "status": result["status"],
        "environment_success": result["environment_success"],
        "native_success_source": "Saved terminal result; stage status is reported separately",
        "pipeline_completed": result["status"]
        in {"plan_finished", "agent_declared_complete", "execution_finished"},
        "mode": result["mode"],
        "suite": result["suite"],
        "task": result["task"],
        "seed": result["seed"],
        "steps": len(actions),
        "first_native_success_action_step": first_success,
        "initial_state_sha256": result["initial_state_sha256"],
        "initial_pixel_sha256": initial_sha,
        "accounting_recomputed": accounting,
        "usage_total": usage_totals,
        "vla_wait_p50_s": float(np.percentile(vla_waits, 50)),
        "vla_wait_p95_s": float(np.percentile(vla_waits, 95)),
        "vla_wait_share": (
            sum(vla_waits) / accounting["model_wait_s"] if accounting["model_wait_s"] else None
        ),
        "raw_token_receipts": receipts,
        "vla_event_receipts": len(chunks),
        "executed_vla_steps": sum(chunk["executed"] for chunk in chunks),
        "discarded_chunk_actions": sum(chunk["discarded"] for chunk in chunks),
        "decoded_video_frames": frame_count,
        "native_supervisor_declared": result.get("native_success_terminal_supervisor"),
        "native_success_source_reads": native_refs,
        "planner_ready_before_file_IO": "end = ready_s if ready_s is not None" in planner_source,
        "operation_s_reported": result["operation_s"],
        "episode_s_reported": result["episode_s"],
        "provenance": {
            "result_sha256": sha(run / "result.json"),
            "model_wait_sha256": sha(run / "model_wait.jsonl"),
            "events_sha256": sha(run / "events.jsonl"),
            "actions_sha256": sha(run / "actions.jsonl"),
            "video_sha256": sha(run / "episode.mp4"),
            "archived_source_sha256": source_hashes,
        },
        "limits": [
            "VLA calls match chunk events; full raw VLA inputs/outputs not archived",
            "No per-action wall intervals; wait/operation exclusion not independently verified",
            "Source hashes computed now; contemporaneous immutable source manifest not saved",
            "simulation.py transitively used by runtime is not in this run's source archive",
            "Native-success terminal supervision affects all applicable policy execution loops",
            "Single development task/seed; not native RPent or Flash replication",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reviews = [audit(run) for run in args.run]
    strict_pair = len(reviews) == 2 and all(
        reviews[0][key] == reviews[1][key]
        for key in ("suite", "task", "seed", "initial_state_sha256", "initial_pixel_sha256")
    )
    output = {
        "reviews": reviews,
        "strict_initial_hash_pair": strict_pair,
        "paired_cost_ratios": None,
        "pairing_reason": "Initial state SHA differs"
        if not strict_pair
        else "Initial hashes match",
        "B_new_model_or_simulator_calls": 0,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(output, handle, indent=2, ensure_ascii=False)
    print(
        json.dumps(
            {
                "reviewed": len(reviews),
                "strict_pair": strict_pair,
                "total_calls": sum(row["accounting_recomputed"]["calls"] for row in reviews),
                "out": str(args.out),
            }
        )
    )


if __name__ == "__main__":
    main()
