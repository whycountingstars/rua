import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rows(folder):
    predictions = folder / "predictions.jsonl"
    result = (
        [json.loads(x) for x in predictions.read_text().splitlines()]
        if predictions.exists()
        else []
    )
    boundaries = folder / "boundaries.json"
    if boundaries.exists():
        result += json.loads(boundaries.read_text())
    for condition in ("original_text", "localization_text"):
        path = folder / (condition + ".json")
        if path.exists():
            result.append(json.loads(path.read_text()))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path)
    parser.add_argument("--base-ablation", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    experiments = {
        "coder_r2_before_visual_bundle_failure": ROOT / "runs/B2_coder_context_20261203_r2",
        "coder_r3_final": ROOT / "runs/B2_coder_context_20261203_r3_final",
        "coder_input_ablation": ROOT / "runs/B2_coder_ablation_20261203",
    }
    if args.base:
        experiments["base_paired"] = args.base
    if args.base_ablation:
        experiments["base_input_ablation"] = args.base_ablation
    results = {}
    for name, folder in experiments.items():
        trials = rows(folder)
        results[name] = dict(
            recorded_attempts=len(trials),
            usage_known=sum(t.get("usage") is not None for t in trials),
            usage_missing=sum(t.get("usage") is None for t in trials),
            input_tokens=sum((t.get("usage") or {}).get("prompt_tokens", 0) for t in trials),
            output_tokens=sum((t.get("usage") or {}).get("completion_tokens", 0) for t in trials),
            request_wall_s=sum(t.get("latency_s", 0) for t in trials),
        )
    result = dict(
        experiments=results,
        known_total_tokens=sum(r["input_tokens"] + r["output_tokens"] for r in results.values()),
        unreturned_model_requests=(
            "r1 failed during CPU encoding before generate; "
            "usage not returned; transfer failures separately recorded"
        ),
        cost_components_not_priced=[
            "GPU allocated wall time",
            "download/CPU hashing",
            "network failures",
            "agent reasoning",
        ],
        tenfold_target_proven=False,
        native_success_improvement_proven=False,
        scope="Research experiment accounting; not a candidate-vs-baseline online episode budget",
        avoid_double_counting=(
            "r3_final used once; partial r3 fetch excluded; r2 successful generations remain extra"
        ),
    )
    with args.out.open("x") as stream:
        stream.write(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
