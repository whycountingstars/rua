import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    commands_path = args.snapshot / "can_projection_confirmation_v1/projection/commands.json"
    commands = read(commands_path)
    audit = read(args.audit)
    key = "can_projection_confirmation_v1/projection/original/move_can_pot_d885e5"
    qualified = audit["paired_full_process_costs"][key]
    if not audit["all_checks_passed"] or not qualified["qualified_equal_success_speed_comparison"]:
        raise ValueError("requires_independently_qualified_complete_comparison")
    rows = []
    for pair in audit["first_attempt_pairs"][key]:
        seed = pair["seed"]
        located = {}
        for index, command in enumerate(commands):
            for treatment in ("original", "projection"):
                if command["label"] == f"{treatment}_move_can_pot_d885e5_{seed}":
                    if treatment in located or command["returncode"] != 0:
                        raise ValueError("duplicate_or_failed_command")
                    located[treatment] = (index, command["seconds"])
        if set(located) != {"original", "projection"}:
            raise ValueError("missing_pair")
        original = located["original"][1]
        candidate = located["projection"][1]
        rows.append(
            dict(
                seed=seed,
                first=min(located, key=lambda item: located[item][0]),
                original_seconds=original,
                candidate_seconds=candidate,
                saved_seconds=original - candidate,
                reduction_fraction=1 - candidate / original,
                original_observe_seconds=pair["original_observe_seconds"],
                candidate_observe_seconds=pair["candidate_observe_seconds"],
            )
        )
    groups = {}
    for order in ("original", "projection"):
        subset = [row for row in rows if row["first"] == order]
        original = sum(row["original_seconds"] for row in subset)
        candidate = sum(row["candidate_seconds"] for row in subset)
        groups[order + "_first"] = dict(
            seeds=[row["seed"] for row in subset],
            original_seconds=original,
            candidate_seconds=candidate,
            reduction_fraction=1 - candidate / original if original else None,
        )
    original_total = sum(row["original_seconds"] for row in rows)
    candidate_total = sum(row["candidate_seconds"] for row in rows)
    assert original_total == qualified["treatments"]["original"]["execution_seconds"]
    assert candidate_total == qualified["treatments"]["projection"]["execution_seconds"]
    report = dict(
        scope="Descriptive_order_and_cost_audit_of_frozen_complete_can_confirmation",
        planned_cases=6,
        valid_paired_cases=len(rows),
        rejected_layout_seeds=qualified["invalid_layout_seeds"],
        rows=rows,
        order_groups=groups,
        every_pair_candidate_faster=all(row["saved_seconds"] > 0 for row in rows),
        qualified_complete_child_reduction=1 - candidate_total / original_total,
        leave_one_pair_out_reductions={
            str(row["seed"]): 1
            - (candidate_total - row["candidate_seconds"])
            / (original_total - row["original_seconds"])
            for row in rows
        },
        total_observe_saved_seconds=sum(
            row["original_observe_seconds"] - row["candidate_observe_seconds"] for row in rows
        ),
        total_child_saved_seconds=original_total - candidate_total,
        common_materialization_included=False,
        source_sha256={
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (commands_path, args.audit, Path(__file__))
        },
        limitations=[
            "Five paired layouts, one observation per arm per layout; not a variance estimate",
            "Order groups are descriptive, not randomized independent treatment arms",
            "Leave-one-pair-out values are sensitivity summaries, not confidence intervals",
            "No paper-wide superiority or task success-rate improvement inferred",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
