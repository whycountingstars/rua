import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from entity_plan import ENTITY_ALIASES, agent_route
from package10_pairs import paired
from package10_score import BENCH_ALIASES, evaluate
from semantic_acceptance import wilson


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(plan, predictions, adapter_sha):
    jobs = {job["packet_id"]: job for job in plan["jobs"]}
    if len(jobs) != len(plan["jobs"]):
        raise ValueError("Duplicate planned packet")
    expected = {(key, condition) for key in jobs for condition in ["baseline", "adapter"]}
    actual = [(row["packet_id"], row["condition"]) for row in predictions]
    if len(set(actual)) != len(actual) or set(actual) != expected:
        raise ValueError("Responses must cover the frozen pairs exactly")
    totals = dict(prompt_tokens=0, completion_tokens=0, total_tokens=0)
    for row in predictions:
        body = jobs[row["packet_id"]]["body"]
        body_sha = hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        if row.get("body_sha256") != body_sha:
            raise ValueError("Response body differs from frozen input")
        if row.get("adapter_enabled") is not (row["condition"] == "adapter"):
            raise ValueError("Adapter toggle differs from condition")
        if row.get("adapter_sha256") != adapter_sha:
            raise ValueError("Candidate adapter identity differs")
        if row.get("error"):
            raise ValueError("Inference error present")
        ids = row.get("generated_ids")
        if not ids or ids != row.get("streamed_ids") or ids[-1] != 248046:
            raise ValueError("Generated stream or frozen chat EOS differs")
        if row.get("output_limit_hit"):
            raise ValueError("Truncated output")
        usage = row.get("usage") or {}
        if usage.get("completion_tokens") != len(ids):
            raise ValueError("Output usage differs from generated IDs")
        for name in totals:
            value = usage.get(name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError("Missing or invalid usage")
            totals[name] += value
        if usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]:
            raise ValueError("Local usage arithmetic differs")
    return dict(requests=len(predictions), all_input_toggle_stream_usage_verified=True, **totals)


def group_review(labels, predictions, aliases):
    identifiers = {r["packet_id"] for r in labels}
    selected = [row for row in predictions if row["packet_id"] in identifiers]
    result = paired(labels, selected, aliases)
    scores = evaluate(labels, selected, aliases, ["baseline", "adapter"])
    gold = {r["packet_id"]: r for r in labels}
    diagnostic_fields = ["family", "skill", "phase", "suite", "grouping", "template_id"]
    diagnostic = {field: defaultdict(lambda: defaultdict(list)) for field in diagnostic_fields}
    route_details = []
    for detail in scores["details"]:
        label = gold[detail["packet_id"]]
        for field in diagnostic_fields:
            if field in label:
                diagnostic[field][label[field]][detail["condition"]].append(detail["correct"])
        if "route" in label and "supported_categories" in label:
            route = (
                agent_route(
                    label["instruction"], detail.get("targets", []), label["supported_categories"]
                )
                if detail["valid"]
                else None
            )
            route_details.append(
                dict(
                    packet_id=detail["packet_id"],
                    condition=detail["condition"],
                    route=route,
                    route_correct=route == label["route"],
                    joint_correct=detail["correct"] and route == label["route"],
                )
            )
    result["diagnostic_groups"] = {
        field: {
            name: {
                condition: dict(correct=sum(values), total=len(values))
                for condition, values in conditions.items()
            }
            for name, conditions in grouped.items()
        }
        for field, grouped in diagnostic.items()
        if grouped
    }
    if route_details:
        result["historical_agent_route"] = dict(
            details=route_details,
            robot_control_executed=False,
            summary={
                condition: dict(
                    total=sum(r["condition"] == condition for r in route_details),
                    route_correct=sum(
                        r["route_correct"] for r in route_details if r["condition"] == condition
                    ),
                    joint_correct=sum(
                        r["joint_correct"] for r in route_details if r["condition"] == condition
                    ),
                )
                for condition in ["baseline", "adapter"]
            },
        )
    for summary in result["scores"].values():
        summary["descriptive_wilson"] = wilson(summary["correct"], summary["total"])
        summary["sample_exceeds_90_percent"] = summary["accuracy"] > 0.9
    result["details"] = scores["details"]
    result["quality_regressions"] = [
        p["packet_id"]
        for p in result["pairs"]
        if p["baseline_correct"] and not p["adapter_correct"]
    ]
    a, b = (result["scores"][c] for c in ["baseline", "adapter"])
    result["total_token_ratio"] = b["total_tokens"] / a["total_tokens"]
    result["all_template_or_family_groups_exceed_90_percent"] = all(
        g["correct"] / g["total"] > 0.9 for g in b["per_group"].values()
    )
    result["real_world_localization_proven"] = False
    return result, selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-run", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--train-run", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--bench", type=Path, required=True)
    parser.add_argument("--regression", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    training = read(args.train_run / "complete.json")
    complete = read(args.eval_run / "complete.json")
    if training["status"] != "complete" or complete["status"] != "complete":
        raise ValueError("Both jobs must be terminal and complete")
    if training["optimizer_steps"] != 100:
        raise ValueError("Candidate is not the fixed final step100")
    predictions = rows(args.eval_run / "predictions.jsonl")
    verified = audit(read(args.plan), predictions, training["adapter_sha256"])
    if complete["model_requests"] != len(predictions):
        raise ValueError("Terminal evaluation request count differs")
    loaded = read(args.eval_run / "load.json")
    if loaded["plan_sha256"] != digest(args.plan):
        raise ValueError("Loaded evaluation plan SHA differs")
    if loaded["adapter_sha256"] != training["adapter_sha256"]:
        raise ValueError("Loaded candidate SHA differs")
    groups = {
        "test": (args.data / "test_scoring.json", None),
        "benchmark": (args.bench / "scoring.json", BENCH_ALIASES),
        "regression": (args.regression / "scoring.json", ENTITY_ALIASES),
    }
    source_jobs = []
    for source in [
        args.data / "test_plan.json",
        args.bench / "plan.json",
        args.regression / "plan.json",
    ]:
        source_jobs.extend(read(source)["jobs"])
    merged_jobs = read(args.plan)["jobs"]
    if {r["packet_id"]: r["body"] for r in source_jobs} != {
        r["packet_id"]: r["body"] for r in merged_jobs
    }:
        raise ValueError("Merged inference bodies differ from A frozen source plans")
    validation_rows = rows(args.train_run / "predictions.jsonl")
    if training["model_requests"] != len(validation_rows):
        raise ValueError("Terminal validation request count differs")
    validation, _ = group_review(read(args.data / "validation_scoring.json"), validation_rows, None)
    result = dict(
        evaluation_audit=verified,
        validation=validation,
        adapter_sha256=training["adapter_sha256"],
        inference_requests=len(predictions) + len(validation_rows),
        deployed=False,
        robot_actions=0,
        localization_measured=False,
        robot_task_success_measured=False,
        model_inference_only=True,
        training_s=training["train_s"],
        training_initial_load_s=read(args.train_run / "adapter_config.json")["load_s"],
        evaluation_load_s=loaded["load_s"],
        raw_sha256=dict(
            train_predictions=digest(args.train_run / "predictions.jsonl"),
            eval_predictions=digest(args.eval_run / "predictions.jsonl"),
            frozen_plan=digest(args.plan),
        ),
    )
    outputs = {}
    coverage = []
    for name, (path, aliases) in groups.items():
        labels = read(path)
        result[name], outputs[name] = group_review(labels, predictions, aliases)
        coverage.extend(r["packet_id"] for r in labels)
    predicted_ids = {r["packet_id"] for r in predictions}
    if len(set(coverage)) != len(coverage) or set(coverage) != predicted_ids:
        raise ValueError("Evaluation groups must partition the inputs exactly")
    result["total_usage"] = {
        key: verified[key] + sum((r.get("usage") or {})[key] for r in validation_rows)
        for key in ["prompt_tokens", "completion_tokens", "total_tokens"]
    }
    result["any_group_quality_regression"] = any(
        result[group]["quality_regressions"] for group in groups
    )
    args.out.mkdir(exist_ok=False)
    for name, selected in outputs.items():
        (args.out / (name + "_predictions.jsonl")).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in selected), encoding="utf-8"
        )
    (args.out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    fields = ["inference_requests", "total_usage", "any_group_quality_regression"]
    print(json.dumps({k: result[k] for k in fields}))


if __name__ == "__main__":
    main()
