import argparse
import json
from collections import Counter
from pathlib import Path


def audit(folder):
    report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(s) for s in (folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    by_tool = Counter()
    stateful_s = 0.0
    for row in rows:
        by_tool[row["tool"]] += row["elapsed_s"]
        if row["stateful"]:
            stateful_s += row["elapsed_s"]
    warm = report.get("policy_wall_s", (report.get("generation") or {}).get("elapsed_s"))
    cold = report.get("total_wall_s", report.get("wall_s"))
    model_requests_s = None
    ledger = folder / "token_ledger.jsonl"
    if ledger.exists():
        attempts = [json.loads(s) for s in ledger.read_text(encoding="utf-8").splitlines()]
        model_requests_s = sum(r["latency_s"] for r in attempts if "latency_s" in r)
    return dict(
        run=str(folder),
        native_success=report.get("environment_success"),
        measured_policy_wall_s=warm,
        measured_total_wall_s=cold,
        measured_stateful_tool_sum_s=stateful_s,
        measured_model_http_sum_s=model_requests_s,
        tool_sum_s=sum(by_tool.values()),
        tool_elapsed_s=dict(by_tool),
        serial_policy_ratio_if_only_model_wait_went_to_zero=stateful_s / warm if warm else None,
        scope="Recorded synchronous run; motion primitive includes server/RPC time",
        limitations=[
            "Tool time is not pure physical motion and is not a universal lower bound",
            "Absent telemetry does not identify network vs model time",
            "Cold startup and warm policy latency must be compared separately",
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = [audit(folder) for folder in args.runs]
    with args.out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(runs=results, latency_target_ratio=0.1), indent=2) + "\n")
    for row in results:
        print(json.dumps(row))


if __name__ == "__main__":
    main()
