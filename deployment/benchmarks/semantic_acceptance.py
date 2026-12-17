import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def wilson(hits, total, z=1.959963984540054):
    if not isinstance(total, int) or total <= 0 or not 0 <= hits <= total:
        raise ValueError("Invalid counts")
    p = hits / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return dict(
        low=center - radius,
        high=center + radius,
        confidence=0.95,
        caveat="Approximate binomial interval; related task observations are not independent",
    )


def assess(labels, details, threshold=0.9):
    expected = {r["packet_id"]: r for r in labels}
    variants = sorted({r["variant"] for r in details})
    result = {}
    for variant in variants:
        selected = [r for r in details if r["variant"] == variant]
        lookup = {r["packet_id"]: r for r in selected}
        if len(lookup) != len(selected) or set(lookup) - set(expected):
            raise ValueError("Duplicate/unknown scored packet")
        grouped = defaultdict(list)
        hits = invalid = 0
        for packet_id, label in expected.items():
            value = lookup.get(packet_id, {})
            correct = bool(value.get("semantic_correct", False))
            hits += correct
            invalid += not value.get("valid", False)
            grouped[label["skill"]].append(correct)
        total = len(expected)
        groups = {
            name: dict(correct=sum(values), total=len(values), accuracy=sum(values) / len(values))
            for name, values in grouped.items()
        }
        result[variant] = dict(
            correct=hits,
            total=total,
            accuracy=hits / total,
            exceeds_90_percent=hits / total > threshold,
            invalid_or_missing=invalid,
            per_skill=groups,
            all_skills_exceed_90_percent=all(g["accuracy"] > threshold for g in groups.values()),
            descriptive_wilson=wilson(hits, total),
            real_world_90_percent_proven=False,
            robot_deployment_approved=False,
            scope=(
                "Offline route/targets semantic screen only; "
                "no instance resolution or robot completion"
            ),
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = assess(
        json.loads(args.labels.read_text(encoding="utf-8")),
        json.loads(args.scores.read_text(encoding="utf-8"))["details"],
    )
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
