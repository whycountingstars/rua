import argparse
import json
import re
import time
from pathlib import Path

import numpy as np


def route_instruction(instruction, supported):
    text = " ".join(instruction.lower().strip().rstrip(".").split())
    if re.fullmatch(r"open the (?:middle|top|bottom) layer of the drawer", text):
        return dict(route="direct_vla", targets=[])
    if text == "turn on the stove":
        return dict(route="direct_vla", targets=[])
    match = re.fullmatch(r"pick (?:up )?the ([a-z ]+) and place it in the basket", text)
    if match:
        target = match[1].replace(" ", "_")
        if " and " in match[1]:
            return None
        return dict(
            route="approach_then_vla" if target in supported else "unsupported_target_fallback",
            targets=[target],
        )
    match = re.fullmatch(r"put both the ([a-z ]+) and the ([a-z ]+) in the basket", text)
    if match:
        targets = [name.removesuffix(" box").replace(" ", "_") for name in match.groups()]
        if any(" and " in name for name in match.groups()) or len(set(targets)) != 2:
            return None
        return dict(
            route="plan_sequence"
            if all(t in supported for t in targets)
            else "unsupported_target_fallback",
            targets=targets,
        )
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(s) for s in args.inputs.read_text(encoding="utf-8").splitlines()]
    predictions, timings = [], []
    for row in rows:
        started = time.perf_counter()
        value = row["model_input"]
        prediction = route_instruction(value["instruction"], value["supported_categories"])
        timings.append(time.perf_counter() - started)
        predictions.append(
            dict(
                packet_id=row["packet_id"],
                prediction=prediction,
                owner="rules" if prediction else "model_or_planner",
                instruction=value["instruction"],
            )
        )
    labels = {r["packet_id"]: r for r in json.loads(args.expected.read_text(encoding="utf-8"))}
    correct = 0
    for row in predictions:
        label, result = labels[row["packet_id"]], row["prediction"]
        row["correct_if_handled"] = bool(
            result
            and result["route"] == label["route"]
            and set(result["targets"]) == set(label["targets"])
        )
        correct += row["correct_if_handled"]
    handled = sum(r["prediction"] is not None for r in predictions)
    summary = dict(
        total=len(rows),
        handled=handled,
        correct_when_handled=correct,
        model_or_planner_required=len(rows) - handled,
        unique_instructions=len({r["instruction"] for r in predictions}),
        cpu_parser_s=dict(p50=float(np.median(timings)), p95=float(np.percentile(timings, 95))),
        model_calls=0,
        token_usage=None,
        scope=(
            "Narrow grammar baseline, no instance identity/vision/robot action "
            "or model savings claim"
        ),
    )
    for name, value in (("predictions.json", predictions), ("summary.json", summary)):
        (args.out / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
