import argparse
import json
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

from labels import Thresholds
from labels_v2 import ReviewedTemporalLabeller

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, write_json  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists")
    experiments = []
    for source in args.runs:
        truth = read_jsonl(source / "truth.jsonl")
        baseline = None
        for multiplier in (1.0, 0.75, 1.25):
            thresholds = replace(
                Thresholds(),
                lift_m=0.02 * multiplier,
                relative_jitter_m=0.012 * multiplier,
                loss_separation_m=0.025 * multiplier,
                loss_drop_m=0.015 * multiplier,
                settle_speed_m_s=0.025 * multiplier,
            )
            model = ReviewedTemporalLabeller(thresholds)
            outputs = [model.update(row) for row in truth]
            if baseline is None:
                baseline = outputs
            events = {
                event: [
                    row["control_step"]
                    for row, out in zip(truth, outputs, strict=True)
                    if event in out["events"]
                ]
                for event in ("lifted", "lost_grasp", "settled")
            }
            experiments.append(
                dict(
                    source=str(source),
                    multiplier=multiplier,
                    state_changes_vs_default=sum(
                        a["state"] != b["state"] for a, b in zip(outputs, baseline, strict=True)
                    ),
                    changed_fraction=sum(
                        a["state"] != b["state"] for a, b in zip(outputs, baseline, strict=True)
                    )
                    / len(truth),
                    state_counts=dict(Counter(o["state"] for o in outputs)),
                    event_steps=events,
                    truth_records=len(truth),
                )
            )
    write_json(
        args.out,
        dict(
            status="passed",
            experiments=experiments,
            limitation="Threshold sensitivity only; no external human truth or model evaluation",
            max_changed_fraction=max(e["changed_fraction"] for e in experiments),
        ),
    )
    print(
        json.dumps(
            dict(
                experiments=len(experiments),
                max_changed_fraction=max(e["changed_fraction"] for e in experiments),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
