import argparse
import json
import math
from collections import Counter
from pathlib import Path

from packets import ROUTES

TARGET_ALIASES = {
    "book": "black_book",
    "yellow_and_white_mug": "white_yellow_mug",
    "white_and_yellow_mug": "white_yellow_mug",
}


def check_prediction(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or set(value) != {"route", "targets"}:
        raise ValueError("Exact route/targets fields required")
    if value["route"] not in ROUTES:
        raise ValueError("Unsupported route")
    targets = value["targets"]
    if (
        not isinstance(targets, list)
        or any(not isinstance(t, str) or not t for t in targets)
        or len(set(targets)) != len(targets)
    ):
        raise ValueError("Unique text targets list required")
    return value


def score(expected, predictions):
    truth = {r["packet_id"]: r for r in expected}
    if len(truth) != len(expected):
        raise ValueError("Duplicate expected packet")
    variants = sorted({r["variant"] for r in predictions})
    if not variants:
        raise ValueError("No actual predictions; do not fabricate an empty model benchmark")
    summaries, details = {}, []
    for variant in variants:
        selected = [r for r in predictions if r["variant"] == variant]
        by_id = {r["packet_id"]: r for r in selected}
        if len(by_id) != len(selected) or set(by_id) - set(truth):
            raise ValueError("Duplicate or unknown prediction packet")
        counts, durations = Counter(), []
        for packet_id, label in truth.items():
            row = by_id.get(packet_id)
            result = dict(
                packet_id=packet_id,
                variant=variant,
                valid=False,
                route_correct=False,
                targets_correct=False,
                semantic_correct=False,
            )
            if row is not None:
                try:
                    value = check_prediction(row["prediction"])
                    original_targets_correct = set(value["targets"]) == set(label["targets"])
                    result.update(
                        valid=True,
                        route_correct=value["route"] == label["route"],
                        targets_correct=(
                            {TARGET_ALIASES.get(t, t) for t in value["targets"]}
                            == {TARGET_ALIASES.get(t, t) for t in label["targets"]}
                        )
                        and len({TARGET_ALIASES.get(t, t) for t in value["targets"]})
                        == len(value["targets"]),
                        strict_targets_correct=original_targets_correct,
                    )
                    result["semantic_correct"] = (
                        result["route_correct"] and result["targets_correct"]
                    )
                except (ValueError, TypeError, KeyError):
                    pass
                elapsed = row.get("model_total_s")
                if (
                    isinstance(elapsed, (float, int))
                    and not isinstance(elapsed, bool)
                    and math.isfinite(elapsed)
                    and elapsed > 0
                ):
                    durations.append(elapsed)
                else:
                    counts["missing_latency"] += 1
                for field in ("input_tokens", "output_tokens"):
                    number = row.get(field)
                    if isinstance(number, int) and not isinstance(number, bool) and number >= 0:
                        counts[field] += number
                    else:
                        counts["missing_" + field] += 1
            else:
                counts["missing_predictions"] += 1
                counts["missing_latency"] += 1
                counts["missing_input_tokens"] += 1
                counts["missing_output_tokens"] += 1
            for field in ("valid", "route_correct", "targets_correct", "semantic_correct"):
                counts[field] += result[field]
            counts["strict_semantic_correct"] += result["route_correct"] and result.get(
                "strict_targets_correct", False
            )
            details.append(result)
        summaries[variant] = dict(
            counts,
            total=len(truth),
            semantic_accuracy=counts["semantic_correct"] / len(truth),
            measured_model_total_s=sum(durations) if durations else None,
            timing_samples=len(durations),
            scope="Offline route/target classification only",
        )
    return dict(
        variants=summaries,
        details=details,
        target_aliases=TARGET_ALIASES,
        latency_ratio_reported=False,
        reason="A speed ratio requires paired identical input/model/hardware and quality review",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = score(
        json.loads(args.expected.read_text(encoding="utf-8")),
        [json.loads(s) for s in args.predictions.read_text(encoding="utf-8").splitlines()],
    )
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps(result["variants"], indent=2))


if __name__ == "__main__":
    main()
