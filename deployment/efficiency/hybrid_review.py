import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    complete = json.loads((args.run / "complete.json").read_text())
    plan = json.loads((args.run / "plan.json").read_text())
    if complete["episodes"] != len(plan["jobs"]):
        raise ValueError("Incomplete paired episode set")
    records = []
    control_files = [
        "run_episode.py",
        "routing.py",
        "simulation.py",
        "execution.py",
        "occlusion.py",
        "agent_tools.py",
        "onnx_locator.py",
    ]
    for job in plan["jobs"]:
        root = args.run / f"{job['mode']}_t{job['task']}_s0"
        result = json.loads((root / "result.json").read_text())
        episode_plan = json.loads((root / "plan.json").read_text())
        if any(
            episode_plan["args"][key] != plan[key]
            for key in ["max_steps", "max_vla_chunks", "budget_s"]
        ):
            raise ValueError("Inconsistent episode budget")
        if episode_plan["args"]["vla_endpoint"] != plan["endpoint"]:
            raise ValueError("Different VLA endpoints in controlled pair")
        if not result["status"] == "completed":
            raise ValueError("Episode exception is a failed run requiring explicit review")
        for name in control_files:
            if (
                hashlib.sha256((root / "source" / name).read_bytes()).hexdigest()
                != plan["sources"][name]
            ):
                raise ValueError("Control source changed after freeze: " + name)
        actions = read_rows(root / "actions.jsonl")
        vla = read_rows(root / "vla_calls.jsonl")
        decisions = read_rows(root / "decisions.jsonl")
        perceptions = read_rows(root / "perceptions.jsonl")
        receipts = read_rows(root / "agent_receipts.jsonl")
        if len(actions) != result["env_steps"] or len(vla) != result["vla_calls"]:
            raise ValueError("Missing execution/accounting records")
        if sum(v["executed_actions"] for v in vla) != sum(a["owner"] == "vla" for a in actions):
            raise ValueError("VLA chunk/actual action accounting mismatch")
        if any(v["predicted_shape"] != [5, 7] for v in vla):
            raise ValueError("Model action horizon changed during fixed pair")
        native = any(a["native_success"] for a in actions)
        if native != result["environment_success"]:
            raise ValueError("Native task success not backed by environment actions")
        request_ids = [d["request_id"] for d in decisions if d["request_vla"]]
        if len(request_ids) != len(set(request_ids)):
            raise ValueError("Duplicate handoff events")
        if {r["request_id"] for r in receipts} != set(request_ids):
            raise ValueError("Agent dispatch receipts missing")
        lookup = {p["frame_id"].rsplit("_", 1)[-1]: p for p in perceptions}
        for decision in decisions:
            prediction = lookup[str(decision["frame_id"])]
            if (
                decision["observation_age_s"] > episode_plan["routing"]["observation_ttl_s"]
                and decision["actionable"]
            ):
                raise ValueError("Stale perception executed a motion")
            if prediction["checkpoint_sha256"] != plan["onnx_sha256"]:
                raise ValueError("Wrong localization model")
        record = dict(
            task=job["task"],
            mode=job["mode"],
            environment_success=native,
            initial_pixel_sha256=result["initial_pixel_sha256"],
            initial_state=result["initial_state"],
            control_s=result["control_s"],
            total_wall_s=result["total_wall_s"],
            vla_calls=len(vla),
            env_steps=len(actions),
            perception_calls=len(perceptions),
            agent_handoffs=len(receipts),
            vla_rpc_s=sum(v["rpc_s"] for v in vla),
            approach_steps=sum(a["owner"] == "perception" for a in actions),
            discarded_actions=sum(v["discarded_actions"] for v in vla),
            handoff_reasons=[d["reason"] for d in decisions if d["request_vla"]],
            locator_latency=None
            if not perceptions
            else dict(
                p50_s=float(np.median([p["model_pipeline_s"] for p in perceptions])),
                p95_s=float(np.percentile([p["model_pipeline_s"] for p in perceptions], 95)),
            ),
            max_observation_age_s=max((d["observation_age_s"] for d in decisions), default=None),
        )
        records.append(record)
    pairs = []
    for task in sorted({r["task"] for r in records}):
        baseline = next(r for r in records if r["task"] == task and r["mode"] == "vla_only")
        candidate = next(r for r in records if r["task"] == task and r["mode"] == "hybrid")
        if baseline["initial_pixel_sha256"] != candidate["initial_pixel_sha256"]:
            raise ValueError("Paired initial RGB differs")
        np.testing.assert_allclose(baseline["initial_state"], candidate["initial_state"], atol=1e-8)
        both_success = baseline["environment_success"] and candidate["environment_success"]
        pairs.append(
            dict(
                task=task,
                baseline=baseline,
                hybrid=candidate,
                both_native_success=both_success,
                successful_task_latency_ratio=candidate["control_s"] / baseline["control_s"]
                if both_success
                else None,
                whole_episode_wall_ratio=candidate["total_wall_s"] / baseline["total_wall_s"]
                if both_success
                else None,
                vla_call_ratio=candidate["vla_calls"] / baseline["vla_calls"]
                if baseline["vla_calls"]
                else None,
            )
        )
    baseline_successes = sum(r["environment_success"] for r in records if r["mode"] == "vla_only")
    candidate_successes = sum(r["environment_success"] for r in records if r["mode"] == "hybrid")
    baseline_total = sum(r["control_s"] for r in records if r["mode"] == "vla_only")
    candidate_total = sum(r["control_s"] for r in records if r["mode"] == "hybrid")
    report = dict(
        pairs=pairs,
        baseline_successes=baseline_successes,
        candidate_successes=candidate_successes,
        episodes_per_arm=len(pairs),
        task_control_latency_ratio=candidate_total / baseline_total,
        ratio_is_successful_completion_comparison=all(p["both_native_success"] for p in pairs),
        native_success_preserved=candidate_successes >= baseline_successes,
        claimed_tenfold_task_speedup=all(
            p["both_native_success"] and p["successful_task_latency_ratio"] <= 0.1 for p in pairs
        ),
        llm_or_coder4b_calls=0,
        token_reduction_evaluated=False,
        source_controls_verified=len(control_files),
        limitations=[
            "Two historical development tasks only; model sampling and time-varying network differ",
            (
                "Explicit task/target supplied; deterministic agent dispatcher; "
                "no complete GPT/4B planning benchmark"
            ),
            (
                "Both arms share same compression relay; "
                "transport effects outside this pair not attributed to routing"
            ),
        ],
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))
    rows = ["|任务|VLA-only 成功/秒/请求|Hybrid 成功/秒/请求|成功任务时延比|", "|---|---|---|---|"]
    for pair in pairs:
        b, c = pair["baseline"], pair["hybrid"]
        ratio = pair["successful_task_latency_ratio"]
        rows.append(
            f"|{pair['task']}|{b['environment_success']}/{b['control_s']:.2f}/{b['vla_calls']}|"
            f"{c['environment_success']}/{c['control_s']:.2f}/{c['vla_calls']}|{ratio}|"
        )
    (args.out / "table.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
