import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from semantic_score import check_prediction, score


def decode(raw, condition):
    if condition != "compact":
        return check_prediction(raw)
    route, targets = raw.strip().split("|")
    return check_prediction(
        dict(route=route, targets=[] if targets == "none" else targets.split(","))
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.run / "predictions.jsonl"
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    plan = json.loads(args.plan.read_text(encoding="utf-8")) if args.plan else None
    conditions = plan["conditions"] if plan else ["full", "compact"]
    if set(r["condition"] for r in rows) - set(conditions):
        raise ValueError("Unknown condition")
    converted = []
    for row in rows:
        usage = row.get("usage") or {}
        record = dict(
            packet_id=row["packet_id"],
            variant=row["condition"],
            model_total_s=row.get("latency_s"),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            scope="node_local_processor_transfer_generate_decode",
        )
        try:
            record["prediction"] = decode(row.get("raw", ""), row["condition"])
        except (ValueError, TypeError):
            record["prediction"] = None
        converted.append(record)
    with (args.out / "normalized_predictions.jsonl").open("x", encoding="utf-8") as handle:
        for row in converted:
            handle.write(json.dumps(row) + "\n")
    scored = score(json.loads(args.expected.read_text(encoding="utf-8")), converted)
    (args.out / "scores.json").write_text(json.dumps(scored, indent=2), encoding="utf-8")
    measures = {}
    for condition in conditions:
        subset = [r for r in rows if r["condition"] == condition]
        measures[condition] = dict(
            requests=len(subset),
            errors=sum(bool(r.get("error")) for r in subset),
            limit_hits=sum(r.get("output_limit_hit", False) for r in subset),
        )
        for output_key, usage_key in (
            ("input_tokens", "prompt_tokens"),
            ("output_tokens", "completion_tokens"),
        ):
            values = [(r.get("usage") or {}).get(usage_key) for r in subset]
            measured = [v for v in values if isinstance(v, int) and not isinstance(v, bool)]
            measures[condition][output_key] = sum(measured) if measured else None
            measures[condition][output_key + "_samples"] = len(measured)
        for key in (
            "latency_s",
            "preprocess_s",
            "transfer_s",
            "generate_s",
            "first_token_s",
            "decode_after_first_s",
        ):
            values = [r[key] for r in subset if r.get(key) is not None]
            measures[condition][key] = dict(
                p50=float(np.median(values)) if values else None,
                p95=float(np.percentile(values, 95)) if values else None,
                total=sum(values) if values else None,
                samples=len(values),
            )
    pairs = []
    for packet_id in sorted({r["packet_id"] for r in rows}):
        pair = dict(packet_id=packet_id, timings={}, correctness={})
        for condition in conditions:
            selected = [
                r for r in rows if r["packet_id"] == packet_id and r["condition"] == condition
            ]
            if len(selected) != 1:
                raise ValueError("Missing/duplicate pair")
            pair["timings"][condition] = selected[0].get("latency_s")
            detail = next(
                d
                for d in scored["details"]
                if d["packet_id"] == packet_id and d["variant"] == condition
            )
            pair["correctness"][condition] = detail["semantic_correct"]
        pairs.append(pair)
    comparisons = {}
    compare_pairs = [(conditions[0], c) for c in conditions[1:]]
    if "policy_full" in conditions and "policy_compact_input" in conditions:
        pair = ("policy_full", "policy_compact_input")
        if pair not in compare_pairs:
            compare_pairs.append(pair)
    for baseline, condition in compare_pairs:
        total_a, total_b = (measures[c]["latency_s"]["total"] for c in (baseline, condition))
        comparisons[baseline + "__" + condition] = dict(
            baseline=baseline,
            total_node_local_ratio=total_b / total_a if total_a and total_b else None,
            lost_correct=sum(
                p["correctness"][baseline] and not p["correctness"][condition] for p in pairs
            ),
            gained_correct=sum(
                not p["correctness"][baseline] and p["correctness"][condition] for p in pairs
            ),
            deployment_accepted=False,
        )
    summary = dict(
        measures=measures,
        scores=scored["variants"],
        pairs=pairs,
        comparisons=comparisons,
        model_requests=len(rows),
        robot_actions=0,
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        limitations=[
            "Text instruction/route classification, not visual reasoning or robot success",
            "Single pass, known development instructions",
            "TTFT includes prefill/first-token generation, not isolated prefill",
            "Node-local synchronized instrumentation, not HTTP or end-to-end robot latency",
            "Missing usage remains explicit in scores; sums include only measured values",
        ],
        model_total_scope="processor/transfer/generate/text-decode node-local wall time",
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "pairs"}, indent=2))


if __name__ == "__main__":
    main()
