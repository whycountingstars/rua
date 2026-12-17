import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    for seed in (110001, 110002, 110003):
        traces = {
            side: [
                json.loads(line)
                for line in (
                    args.root
                    / side
                    / "stack_bowls_two_79dfa1"
                    / f"planner_reset_trace_{seed}.jsonl"
                )
                .read_bytes()
                .splitlines()
            ]
            for side in ("cold", "resident")
        }
        plans = {side: [r for r in data if r["event"] == "plan"] for side, data in traces.items()}
        a, b = plans["cold"], plans["resident"]
        keys = ("method", "start_joints_rounded", "targets", "arm")
        first_input, first_result = None, None
        for index, (x, y) in enumerate(zip(a, b, strict=False)):
            same = all(x.get(key) == y.get(key) for key in keys)
            if first_input is None and not same:
                first_input = dict(index=index, cold=x, resident=y)
            if first_result is None and any(
                x.get(key) != y.get(key) for key in ("status", "position", "velocity")
            ):
                first_result = dict(index=index, logged_inputs_equal=same, cold=x, resident=y)
        rows.append(
            dict(
                seed=seed,
                reset_events={
                    side: sum(r["event"] == "reset_after_original_warmup" for r in trace)
                    for side, trace in traces.items()
                },
                plan_count={side: len(trace) for side, trace in plans.items()},
                first_logged_input_difference=first_input,
                first_result_difference=first_result,
            )
        )
    report = dict(
        scope="actual_original_planner_trace_comparison_no_simulation",
        seeds=rows,
        limits=[
            "Logged inputs include rounded joints and target poses, not complete planner state",
            "Different result hashes do not identify their underlying root cause",
            "Input count differences are retained even though shared-index comparison uses zip",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            [
                dict(
                    seed=row["seed"],
                    reset_events=row["reset_events"],
                    plan_count=row["plan_count"],
                    first_result_index=row["first_result_difference"]["index"]
                    if row["first_result_difference"]
                    else None,
                )
                for row in rows
            ]
        )
    )


if __name__ == "__main__":
    main()
