import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from entity_plan import ENTITY_ALIASES
from package10_score import BENCH_ALIASES, evaluate
from semantic_acceptance import wilson

ALIASES = {"strict": None, "benchmark": BENCH_ALIASES, "regression": ENTITY_ALIASES}


def sha_body(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_inputs(plan, predictions, conditions, identities):
    jobs = {job["packet_id"]: job for job in plan["jobs"]}
    keys = [(r["packet_id"], r["condition"]) for r in predictions]
    expected = {(key, c) for key in jobs for c in conditions}
    if len(jobs) != len(plan["jobs"]) or len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError("Frozen input pairs are missing, duplicated or unknown")
    for row in predictions:
        if row.get("body_sha256") != sha_body(jobs[row["packet_id"]]["body"]):
            raise ValueError("Prediction body differs from frozen plan")
        if row.get("adapter_sha256") != identities[row["condition"]]:
            raise ValueError("Wrong adapter artifact identity")
        if row["condition"] in ["prior", "candidate"] and row.get("adapter_enabled") is not True:
            raise ValueError("Prior/candidate must both enable their adapter")
        if row.get("error"):
            continue
        generated = row.get("generated_ids")
        if not generated or generated != row.get("streamed_ids"):
            raise ValueError("Generated stream mismatch")
        if generated[-1] != 248046 or row.get("output_limit_hit"):
            raise ValueError("EOS or truncation differs")
        usage = row.get("usage") or {}
        if any(
            type(usage.get(k)) is not int or usage[k] < 0
            for k in ["prompt_tokens", "completion_tokens", "total_tokens"]
        ):
            raise ValueError("Missing or invalid local usage")
        if usage["completion_tokens"] != len(generated):
            raise ValueError("Generated IDs and output usage differ")
        if usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
            raise ValueError("Local usage arithmetic differs")
    return dict(
        responses=len(predictions),
        complete_input_pairs=True,
        body_and_adapter_sha_verified=True,
        inference_errors=sum(bool(r.get("error")) for r in predictions),
    )


def score(labels, predictions, conditions=("prior", "candidate")):
    if len({r["packet_id"] for r in labels}) != len(labels):
        raise ValueError("Duplicate scoring ID")
    known = {r["packet_id"] for r in labels}
    keys = [(r["packet_id"], r["condition"]) for r in predictions]
    if len(set(keys)) != len(keys) or any(key not in known for key, _ in keys):
        raise ValueError("Duplicate or unknown response")
    groups = defaultdict(list)
    for label in labels:
        groups[label.get("evaluation_group", "validation")].append(label)
    result = {}
    for name, gold in groups.items():
        profiles = {r.get("score_profile", "strict") for r in gold}
        if len(profiles) != 1 or not profiles <= set(ALIASES):
            raise ValueError("Mixed or unknown group scoring profile")
        ids = {r["packet_id"] for r in gold}
        raw = [
            dict(r, raw="") if r.get("error") else r for r in predictions if r["packet_id"] in ids
        ]
        scored = evaluate(gold, raw, ALIASES[next(iter(profiles))], conditions)
        strict = evaluate(gold, raw, None, conditions)
        for condition in conditions:
            summary = scored["summary"][condition]
            summary["strict_literal_correct"] = strict["summary"][condition]["correct"]
            summary["descriptive_wilson"] = wilson(summary["correct"], summary["total"])
        details = {(r["packet_id"], r["condition"]): r for r in scored["details"]}
        raw_lookup = {(r["packet_id"], r["condition"]): r for r in raw}
        diagnostics = {}
        for field in ["family", "environment", "skill", "phase", "template_id"]:
            values = sorted({r[field] for r in gold if field in r})
            if values:
                diagnostics[field] = {
                    value: {
                        condition: dict(
                            correct=sum(
                                details[(r["packet_id"], condition)]["correct"]
                                for r in gold
                                if r.get(field) == value
                            ),
                            total=sum(r.get(field) == value for r in gold),
                        )
                        for condition in conditions
                    }
                    for value in values
                }
        pairs, capabilities = [], defaultdict(list)
        for label in gold:
            key = label["packet_id"]
            a, b = [details[(key, c)] for c in conditions]
            first, second = [raw_lookup.get((key, c), {}) for c in conditions]
            pair = dict(
                packet_id=key,
                prior_correct=a["correct"],
                candidate_correct=b["correct"],
                raw_equal=bool(first and second) and first.get("raw") == second.get("raw"),
                generated_ids_equal=bool(first.get("generated_ids"))
                and first.get("generated_ids") == second.get("generated_ids"),
                prior_s=first.get("latency_s"),
                candidate_s=second.get("latency_s"),
            )
            pairs.append(pair)
            capabilities["targets_" + str(len(label["targets"]))].append(pair)
            if any("_and_" in target for target in label["targets"]):
                capabilities["compound_color"].append(pair)
        switches = {}
        for condition in conditions:
            selected = [r for r in raw if r["condition"] == condition]
            values = [r.get("adapter_restore_s", r.get("weight_switch_s")) for r in selected]
            values = [v for v in values if isinstance(v, (int, float))]
            switches[condition] = dict(
                total_s=sum(values),
                samples=len(values),
                p50_s=float(np.median(values)) if values else None,
                scope="Experiment condition switching, excluded from instrumented model latency",
            )
        a, b = [scored["summary"][c] for c in conditions]
        result[name] = dict(
            scores=scored["summary"],
            details=scored["details"],
            pairs=pairs,
            gains=[
                p["packet_id"] for p in pairs if not p["prior_correct"] and p["candidate_correct"]
            ],
            losses=[
                p["packet_id"] for p in pairs if p["prior_correct"] and not p["candidate_correct"]
            ],
            per_capability={
                k: dict(
                    total=len(v),
                    prior=sum(p["prior_correct"] for p in v),
                    candidate=sum(p["candidate_correct"] for p in v),
                )
                for k, v in capabilities.items()
            },
            diagnostic_groups=diagnostics,
            model_wall_ratio=(b["latency_s"]["total"] / a["latency_s"]["total"])
            if a["latency_s"]["total"] and b["latency_s"]["total"]
            else None,
            total_token_ratio=b["total_tokens"] / a["total_tokens"]
            if a["total_tokens"] and b["total_tokens"]
            else None,
            experiment_switching=switches,
            exact_raw_equal=sum(p["raw_equal"] for p in pairs),
            generated_ids_equal=sum(p["generated_ids_equal"] for p in pairs),
            deployed=False,
            localization_measured=False,
            robot_task_success_measured=False,
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--identities", type=Path, required=True)
    parser.add_argument("--conditions", nargs=2, default=["prior", "candidate"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    predictions = [
        json.loads(line) for line in args.predictions.read_text(encoding="utf-8").splitlines()
    ]
    audit = validate_inputs(read(args.plan), predictions, args.conditions, read(args.identities))
    summary = score(read(args.labels), predictions, args.conditions)
    args.out.mkdir(exist_ok=False)
    (args.out / "summary.json").write_text(
        json.dumps(
            dict(
                input_audit=audit,
                groups=summary,
                predictions_sha256=hashlib.sha256(args.predictions.read_bytes()).hexdigest(),
                plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {g: {c: s["correct"] for c, s in r["scores"].items()} for g, r in summary.items()}
        )
    )


if __name__ == "__main__":
    main()
