import argparse
import ast
import hashlib
import json
import math
from collections import Counter
from itertools import pairwise
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(run):
    report = load(run / "report.json")
    plan = load(run / "plan.json")
    engine = load(run / "engine_result.json")
    events = rows(run / "events.jsonl")
    actions = rows(run / "actions.jsonl")
    stages = plan["stages"]
    stage_ids = [stage["id"] for stage in stages]
    sources = {name: digest(run / "sources" / name) for name in report["source_sha256"]}
    assert sources == report["source_sha256"], "Archived source SHA mismatch"
    assert report["truth_for_control"] is True and report["truth_for_checks"] is True
    assert report["online_4b"] is False and report["model_requests"] == 0
    assert report["snapshot_restores_during_task"] == report["environment_resets_during_task"] == 0
    assert report["status"] == engine["status"]
    assert report["completed_stages"] == engine["completed"]
    assert report["reason"] == engine["reason"]
    assert report["blocked_stage"] == engine["blocked_stage"]
    assert [row["sequence"] for row in events] == list(range(1, len(events) + 1))
    assert all(a["step"] <= b["step"] for a, b in pairwise(events))
    assert all(a["wall_monotonic_s"] <= b["wall_monotonic_s"] for a, b in pairwise(events))

    engine_names = {row["event"] for row in engine["events"]}
    logged_engine = [row for row in events if row["event"] in engine_names]
    assert len(logged_engine) == len(engine["events"])
    for logged, original in zip(logged_engine, engine["events"], strict=True):
        assert all(logged[key] == value for key, value in original.items())
    assert [row["step"] for row in actions] == list(range(1, len(actions) + 1))
    assert len(actions) == report["control_steps"]
    assert actions, "No physical action evidence"
    for row in actions:
        assert len(row["action"]) == 7
        assert all(math.isfinite(x) and abs(x) <= 1.000000001 for x in row["action"])
        assert all(math.isfinite(x) for x in row["eef_m"])
    for before, after in pairwise(actions):
        assert abs(after["simulation_time_s"] - before["simulation_time_s"] - 0.05) < 1e-8
    assert actions[-1]["native_success_scorer"] == report["native_success"]
    assert math.isclose(report["simulation_duration_s"], len(actions) * 0.05)

    starts = Counter(row["stage_id"] for row in events if row["event"] == "stage_started")
    recoveries = Counter(row["stage_id"] for row in events if row["event"] == "recovery_started")
    assert dict(starts) == report["execution_counts"]
    assert dict(recoveries) == report["recovery_counts"]
    assert list(starts) == stage_ids and all(value == 1 for value in starts.values())
    assert (
        sum(row["event"] == "effect_checked" for row in events) + len(stages)
        == report["check_count"]
    )

    checks = [row for row in events if row["event"] == "effect_checked"]
    for row in checks:
        evidence = row["evidence"]
        if row["effect"] == "in_basket_and_settled":
            expected = (
                evidence["predicate_in"]
                and evidence["speed_m_s"] < 0.03
                and evidence["eef_distance_m"] > 0.09
                and evidence["gripper_open"]
            )
            assert row["status"] == ("pass" if expected else "fail")
        assert evidence["step"] == row["step"]

    recovery_details = []
    for start in (row for row in events if row["event"] == "recovery_started"):
        finish = next(
            row
            for row in events
            if row["sequence"] > start["sequence"]
            and row["event"] == "recovery_finished"
            and row["stage_id"] == start["stage_id"]
            and row["attempt"] == start["attempt"]
        )
        motion = [row for row in actions if start["step"] < row["step"] <= finish["step"]]
        assert motion and all(row["attempt"] == "physical_recovery" for row in motion)
        assert all(row["subject"] == start["subject"] for row in motion)
        active_index = stage_ids.index(start["active_stage_id"])
        next_transition = next(
            row["sequence"]
            for row in events
            if row["sequence"] > finish["sequence"]
            and row["event"] in {"stage_completed", "recovery_started", "plan_blocked"}
        )
        rechecks = [row for row in checks if finish["sequence"] < row["sequence"] < next_transition]
        assert set(row["stage_id"] for row in rechecks) == set(stage_ids[: active_index + 1])
        recovery_details.append(
            {
                "stage_id": start["stage_id"],
                "subject": start["subject"],
                "start_step": start["step"],
                "end_step": finish["step"],
                "physical_steps": len(motion),
                "rechecked_stages": [row["stage_id"] for row in rechecks],
            }
        )

    source_tree = ast.parse((run / "sources/staged_simulation.py").read_text(encoding="utf-8"))
    adapter = next(
        node
        for node in ast.walk(source_tree)
        if isinstance(node, ast.ClassDef) and node.name == "OracleSimulationAdapter"
    )
    forbidden = {"reset", "set_state", "set_state_from_flattened", "set_init_state", "restore"}
    assert not [
        node.func.attr
        for node in ast.walk(adapter)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in forbidden
    ], "Adapter contains direct state reset/restore calls"

    faults = [row for row in events if row["event"] == "fault_injection"]
    assert bool(faults) == report["miss_injected"]
    return {
        "run": str(run),
        "scenario": report["scenario"],
        "status": report["status"],
        "native_success": report["native_success"],
        "reason": report["reason"],
        "completed_stages": report["completed_stages"],
        "control_steps": len(actions),
        "execution_counts": dict(starts),
        "recovery_counts": dict(recoveries),
        "recoveries": recovery_details,
        "faults": faults,
        "grasp_checks": [row for row in events if row["event"] == "grasp_check"],
        "source_sha256": sources,
        "report_sha256": digest(run / "report.json"),
        "actions_sha256": digest(run / "actions.jsonl"),
        "events_sha256": digest(run / "events.jsonl"),
        "limits": [
            "Oracle-guided and oracle-checked diagnostic; no learned policy claim",
            "No direct reset/restore calls in archived adapter; not a full call-graph proof",
            "One fixed task/seed; no independent-layout success-rate estimate",
            "Predicate/speed receipts recomputed from logs, not from saved simulator states",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {"reviews": [audit(run) for run in args.run], "success": True}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps({"success": True, "runs": len(result["reviews"]), "out": str(args.out)}))


if __name__ == "__main__":
    main()
