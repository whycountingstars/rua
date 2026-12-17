import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from review_semantic_run import decode
from semantic_score import score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    labels = json.loads(args.expected.read_text(encoding="utf-8"))
    runs = {}
    errors = []
    for name, path in (("baseline", args.baseline), ("candidate", args.candidate)):
        rows = [json.loads(s) for s in (path / "predictions.jsonl").read_text().splitlines()]
        keyed = {(r["packet_id"], r["condition"]): r for r in rows}
        if len(keyed) != len(rows):
            raise ValueError("Duplicate raw model response")
        predictions = []
        for job in plan["jobs"]:
            key = (job["packet_id"], job["condition"])
            row = keyed.get(key)
            if row is None:
                errors.append(name + "/missing/" + str(key))
                continue
            expected_sha = hashlib.sha256(
                json.dumps(job["body"], sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            if row.get("body_sha256") != expected_sha:
                errors.append(name + "/body/" + str(key))
            try:
                prediction = decode(row.get("raw", ""), job["condition"])
            except (ValueError, TypeError):
                prediction = None
            predictions.append(
                dict(
                    packet_id=key[0],
                    variant=key[1],
                    prediction=prediction,
                    model_total_s=row.get("latency_s"),
                    input_tokens=(row.get("usage") or {}).get("prompt_tokens"),
                    output_tokens=(row.get("usage") or {}).get("completion_tokens"),
                )
            )
        scored = score(labels, predictions)
        runs[name] = dict(
            rows=keyed,
            scores=scored,
            load=json.loads((path / "load.json").read_text()),
            raw_sha256=hashlib.sha256((path / "predictions.jsonl").read_bytes()).hexdigest(),
        )
        if (
            runs[name]["load"].get("plan_sha256")
            != hashlib.sha256(args.plan.read_bytes()).hexdigest()
        ):
            errors.append(name + "/load_plan_sha")
    if runs["baseline"]["load"].get("pci") != runs["candidate"]["load"].get("pci"):
        errors.append("different_runtime_pci")
    if runs["baseline"]["load"].get("versions") != runs["candidate"]["load"].get("versions"):
        errors.append("different_base_versions")
    comparisons = {}
    for condition in plan["conditions"]:
        pairs = []
        for packet_id in plan["packet_ids"]:
            key = (packet_id, condition)
            if any(key not in runs[name]["rows"] for name in runs):
                continue
            a, b = (runs[name]["rows"][key] for name in ("baseline", "candidate"))
            if a.get("instrumented") != b.get("instrumented"):
                errors.append("different_timing_instrumentation/" + str(key))
            pairs.append(
                dict(
                    packet_id=packet_id,
                    raw_identical=a.get("raw") == b.get("raw"),
                    generated_ids_identical=a.get("generated_ids") == b.get("generated_ids"),
                    baseline_s=a.get("latency_s"),
                    candidate_s=b.get("latency_s"),
                    candidate_post_initial_group=bool(b.get("warm")),
                )
            )
        measured = [
            p for p in pairs if p["baseline_s"] is not None and p["candidate_s"] is not None
        ]
        warm = [p for p in measured if p["candidate_post_initial_group"]]
        comparisons[condition] = dict(
            pairs=len(pairs),
            raw_identical=sum(p["raw_identical"] for p in pairs),
            generated_ids_identical=sum(p["generated_ids_identical"] for p in pairs),
            baseline_score=runs["baseline"]["scores"]["variants"].get(condition),
            candidate_score=runs["candidate"]["scores"]["variants"].get(condition),
            all_node_local_ratio=(
                sum(p["candidate_s"] for p in measured) / sum(p["baseline_s"] for p in measured)
            )
            if measured
            else None,
            candidate_post_initial_group_subset=dict(
                n=len(warm),
                node_local_ratio=(
                    sum(p["candidate_s"] for p in warm) / sum(p["baseline_s"] for p in warm)
                )
                if warm
                else None,
                baseline_p50=float(np.median([p["baseline_s"] for p in warm])) if warm else None,
                candidate_p50=float(np.median([p["candidate_s"] for p in warm])) if warm else None,
            ),
            details=pairs,
        )
    output = dict(
        comparisons=comparisons,
        input_binding_errors=errors,
        loads={name: value["load"] for name, value in runs.items()},
        raw_sha256={name: value["raw_sha256"] for name, value in runs.items()},
        deployed=False,
        robot_actions=0,
        scope="Instrumented node-local model backend comparison; not full robot task latency",
        cold_jit_cannot_be_removed_from_total=True,
        post_initial_group_does_not_guarantee_jit_warm=True,
    )
    (args.out / "summary.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in output.items() if k != "comparisons"}, indent=2))


if __name__ == "__main__":
    main()
