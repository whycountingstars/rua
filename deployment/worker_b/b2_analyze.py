import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from dataset import load_dataset  # noqa: E402
from evaluate import evaluate  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--coder", type=Path, required=True)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--ablation", type=Path)
    parser.add_argument("--base-ablation", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    plan = json.loads((ROOT / "runs/B2_plan_20261203/plan.json").read_text())
    data, samples = load_dataset(Path(plan["dataset"]) / "manifest.jsonl")
    ids = {s["sample_id"] for s in plan["samples"]}
    samples = [s for s in samples if s["sample_id"] in ids]
    predictions = {}
    results = {}
    for name, folder in [("coder", args.coder), ("base", args.base), ("ablation", args.ablation)]:
        if folder is None:
            continue
        if not (folder / "complete.json").exists():
            raise ValueError("Cannot score incomplete model run")
        rows = [json.loads(x) for x in (folder / "predictions.jsonl").read_text().splitlines()]
        if name == "ablation":
            for condition in sorted({(r["image_side"], r["content_order"]) for r in rows}):
                subset = [r for r in rows if (r["image_side"], r["content_order"]) == condition]
                subset_ids = {r["sample_id"] for r in subset}
                key = f"{condition[0]}_{condition[1]}"
                result = evaluate(
                    data, [s for s in samples if s["sample_id"] in subset_ids], subset
                )
                result["resizing_policy"] = (
                    "Normalized output projected to original square frame; "
                    "inputs explicitly resized, original labels unchanged"
                )
                results[key] = result
                (args.out / (key + ".json")).write_text(json.dumps(result, indent=2))
        else:
            if len(rows) != 24 or len({r["sample_id"] for r in rows}) != 24:
                raise ValueError("Missing or duplicated paired queries")
            predictions[name] = rows
            result = evaluate(data, samples, rows)
            results[name] = result
            (args.out / (name + ".json")).write_text(json.dumps(result, indent=2))
    if args.ablation:
        first8 = {s["sample_id"] for s in plan["samples"][:8]}
        result = evaluate(
            data,
            [s for s in samples if s["sample_id"] in first8],
            [r for r in predictions["coder"] if r["sample_id"] in first8],
        )
        results["1024_text_image"] = result
        (args.out / "1024_text_image.json").write_text(json.dumps(result, indent=2))
    if args.base_ablation:
        folder = args.base_ablation
        if not (folder / "complete.json").exists():
            raise ValueError("Base ablation incomplete")
        rows = [json.loads(x) for x in (folder / "predictions.jsonl").read_text().splitlines()]
        first8 = {s["sample_id"] for s in plan["samples"][:8]}
        for condition in [(256, "text_image"), (256, "image_text"), (1024, "image_text")]:
            subset = [r for r in rows if (r["image_side"], r["content_order"]) == condition]
            if len(subset) != 8:
                raise ValueError("Expected 8 base ablation queries per condition")
            key = f"base_{condition[0]}_{condition[1]}"
            result = evaluate(data, [s for s in samples if s["sample_id"] in first8], subset)
            results[key] = result
            (args.out / (key + ".json")).write_text(json.dumps(result, indent=2))
        result = evaluate(
            data,
            [s for s in samples if s["sample_id"] in first8],
            [r for r in predictions["base"] if r["sample_id"] in first8],
        )
        results["base_1024_text_image"] = result
        (args.out / "base_1024_text_image.json").write_text(json.dumps(result, indent=2))
    historical = json.loads(
        (ROOT / "runs/B_visual_20261203/evaluation_temperature_0.json").read_text()
    )
    paired = {}
    if "base" in results:
        base = {r["sample_id"]: r for r in results["base"]["details"]}
        transitions = Counter()
        for row in results["coder"]["details"]:
            left = base[row["sample_id"]]["semantic_correct"]
            right = row["semantic_correct"]
            transitions[f"base_{left}_coder_{right}"] += 1
        paired = dict(transitions)
    coder_map = {r["sample_id"]: r for r in results["coder"]["details"]}
    replay_changes = [
        d["sample_id"]
        for d in historical["details"]
        if d["semantic_correct"] != coder_map[d["sample_id"]]["semantic_correct"]
    ]
    summary = dict(
        results={k: {a: b for a, b in v.items() if a != "details"} for k, v in results.items()},
        paired_base_coder=paired,
        historical_coder_semantic_changes=replay_changes,
        preselected_queries=True,
        training=False,
        labels_now_known=True,
        limitations=[
            "24 queries share 6 images and similar tasks; no independent generalized rate",
            "A paired diagnostic under shared processor/generation config; not GRPO causal proof",
            "Ablation uses the same 8 queries for all conditions; no prompt tuning",
            "No code execution or task-success claim from full-prompt generated cells",
        ],
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
