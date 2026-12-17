import argparse
import json
from collections import Counter
from pathlib import Path


def coverage_report(splits):
    positives = Counter(
        row["target_id"] for row in splits["train"] if row["answer"]["visibility"] == "visible"
    )
    result = {}
    for split in ("validation", "test"):
        rows = [r for r in splits[split] if r["answer"]["visibility"] == "visible"]
        counts = Counter(r["target_id"] for r in rows)
        missing = {key: count for key, count in counts.items() if not positives[key]}
        result[split] = dict(
            visible_queries=len(rows),
            target_counts=dict(counts),
            missing_positive_training_targets=missing,
            unseen_target_queries=sum(missing.values()),
        )
    return dict(
        schema="rua.training.target_coverage.v1",
        positive_train_counts=dict(positives),
        evaluation=result,
        known_target_generalization_ready=all(
            not r["missing_positive_training_targets"] for r in result.values()
        ),
        caveat="Exact instance-name coverage; not synonym/class or visual-disambiguation proof",
        rules=[
            "Declare closed-set vs novel-category track before training",
            "Known-target track requires train positives without leaking eval task families",
            "Novel-target track must report category-disjoint evidence separately",
            "Same-class instances need visible relations or reference exemplars, not suffix alone",
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    splits = {
        s: [
            json.loads(line)
            for line in (args.plan / (s + ".jsonl")).read_text(encoding="utf-8").splitlines()
        ]
        for s in ("train", "validation", "test")
    }
    report = coverage_report(splits)
    with args.out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
