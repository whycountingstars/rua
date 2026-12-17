import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from entity_plan import ENTITY_ALIASES
from package10_score import BENCH_ALIASES, evaluate


def paired(labels, rows, aliases=None):
    scores = evaluate(labels, rows, aliases, ["baseline", "adapter"])
    details = {(r["packet_id"], r["condition"]): r for r in scores["details"]}
    keyed = {(r["packet_id"], r["condition"]): r for r in rows}
    pairs = []
    buckets = defaultdict(list)
    for label in labels:
        key = label["packet_id"]
        a, b = (details[(key, c)] for c in ("baseline", "adapter"))
        raw_a, raw_b = (keyed.get((key, c), {}) for c in ("baseline", "adapter"))
        body_a, body_b = raw_a.get("body_sha256"), raw_b.get("body_sha256")
        row = dict(
            packet_id=key,
            baseline_correct=a["correct"],
            adapter_correct=b["correct"],
            baseline_s=raw_a.get("latency_s"),
            adapter_s=raw_b.get("latency_s"),
            body_sha_verified=bool(body_a and body_a == body_b),
            body_sha_missing=not bool(body_a and body_b),
            target_count=len(label["targets"]),
            multiword_color=any("_and_" in t for t in label["targets"]),
        )
        pairs.append(row)
        buckets["targets_" + str(len(label["targets"]))].append(row)
        if row["multiword_color"]:
            buckets["compound_color"].append(row)
    transitions = defaultdict(int)
    for pair in pairs:
        transitions[f"baseline_{pair['baseline_correct']}_adapter_{pair['adapter_correct']}"] += 1
    timing = [p for p in pairs if p["baseline_s"] is not None and p["adapter_s"] is not None]
    return dict(
        scores=scores["summary"],
        transitions=dict(transitions),
        pairs=pairs,
        per_capability={
            name: dict(
                total=len(values),
                baseline=sum(v["baseline_correct"] for v in values),
                adapter=sum(v["adapter_correct"] for v in values),
            )
            for name, values in buckets.items()
        },
        model_wall_ratio=(
            sum(p["adapter_s"] for p in timing) / sum(p["baseline_s"] for p in timing)
        )
        if timing
        else None,
        body_hash_mismatches=[
            p["packet_id"]
            for p in pairs
            if not p["body_sha_missing"] and not p["body_sha_verified"]
        ],
        body_hash_missing=sum(p["body_sha_missing"] for p in pairs),
        adapter_p50=float(np.median([p["adapter_s"] for p in timing])) if timing else None,
        deployed=False,
        training_cost_included_in_ratio=False,
        timing_scope="Paired instrumented model inference only, not training/install/robot task",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument(
        "--profile", choices=["strict", "benchmark", "regression"], default="strict"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    rows = [json.loads(s) for s in args.predictions.read_text(encoding="utf-8").splitlines()]
    aliases = {"strict": None, "benchmark": BENCH_ALIASES, "regression": ENTITY_ALIASES}[
        args.profile
    ]
    result = paired(labels, rows, aliases)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k not in ["scores", "pairs"]}, indent=2))


if __name__ == "__main__":
    main()
