import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, write_json  # noqa: E402
from evaluate import evaluate  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.plan / "plan.json").read_text())
    dataset = Path(plan["dataset"])
    all_samples = {row["sample_id"]: row for row in read_jsonl(dataset / "manifest.jsonl")}
    args.out.mkdir(parents=True, exist_ok=False)
    scores, transitions = {}, {}
    for split in ("validation", "test"):
        selected = read_jsonl(args.plan / (split + ".jsonl"))
        ids = {r["sample_id"] for r in selected}
        samples = [all_samples[key] for key in sorted(ids)]
        scores[split] = {}
        trials = {}
        for stage in ("before", "after"):
            rows = read_jsonl(args.results / f"predictions_{stage}.jsonl")
            predictions = [r for r in rows if r["split"] == split]
            if len(predictions) != len(ids) or {r["sample_id"] for r in predictions} != ids:
                raise ValueError("Missing or duplicated pre-fixed evaluation query")
            score = evaluate(dataset, samples, predictions)
            write_json(args.out / f"{split}_{stage}.json", score)
            scores[split][stage] = {k: v for k, v in score.items() if k != "details"}
            trials[stage] = {row["sample_id"]: row for row in score["details"]}
        changes = Counter()
        for key in ids:
            before, after = trials["before"][key], trials["after"][key]
            changes[
                ("correct" if before["semantic_correct"] else "wrong")
                + "_to_"
                + ("correct" if after["semantic_correct"] else "wrong")
            ] += 1
        transitions[split] = dict(changes)
    training = json.loads((args.results / "result.json").read_text())
    validation_rows = read_jsonl(args.plan / "validation.jsonl")
    validation_loss_subset = [
        dict(sample_id=r["sample_id"], visibility=r["answer"]["visibility"])
        for r in validation_rows[:4]
    ]
    predicted_visibility = {}
    accounting = {}
    for stage in ("before", "after"):
        rows = read_jsonl(args.results / f"predictions_{stage}.jsonl")
        counts = Counter()
        for row in rows:
            try:
                counts[json.loads(row["selection"])["visibility"]] += 1
            except (ValueError, TypeError, KeyError):
                counts["invalid_format"] += 1
        predicted_visibility[stage] = dict(counts)
        accounting[stage] = dict(
            prompt_tokens=sum(r["usage"]["prompt_tokens"] for r in rows),
            completion_tokens=sum(r["usage"]["completion_tokens"] for r in rows),
            request_wall_s=sum(r["latency_s"] for r in rows),
        )
    summary = dict(
        status="passed",
        experiment_scope="64-step bounded locator adaptation pilot",
        training=training,
        teacher_forced_validation_loss_subset=validation_loss_subset,
        predicted_visibility=predicted_visibility,
        inference_accounting=accounting,
        evaluation=scores,
        paired_transitions=transitions,
        base_original_model_preserved=True,
        test_used_for_selection=False,
        deployment_ready=False,
        token_savings_proven=False,
        real_time_fps_proven=False,
        limitations=[
            "validation loss measured only first four absence/unknown queries, no visible target",
            "r1 collapses largely to unknown; do not use latency/token reduction as a saving claim",
            "16 validation/16 test correlated synthetic queries; small, unequal class counts",
            "same original PyRUA GRPO checkpoint before/after, no generic Qwen comparison",
            "format improvement and loss reduction alone do not prove correct localization",
            "position metrics are pixel/surface contracts, not complete robotic success",
            "no training temporal states, task completion or end-to-end cost comparison",
        ],
    )
    write_json(args.out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
