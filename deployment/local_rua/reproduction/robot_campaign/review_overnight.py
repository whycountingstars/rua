import argparse
import hashlib
import json
import statistics
from pathlib import Path


def jsonl(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def load_campaign(campaign):
    rows = jsonl(campaign / "results/episodes.jsonl")
    output = []
    for row in rows:
        directory = campaign / "evidence" / row["episode_id"]
        if json.loads((directory / "episode.json").read_bytes()) != row:
            raise ValueError("episode_record_mismatch:" + str(directory))
        calls_path = directory / "calls.jsonl"
        calls = jsonl(calls_path) if calls_path.exists() else []
        if len(calls) != row["primitive_calls"]:
            raise ValueError("primitive_count_mismatch:" + str(directory))
        if [call["i"] for call in calls] != list(range(len(calls))):
            raise ValueError("primitive_sequence_mismatch:" + str(directory))
        if not row["infra_failure"] and not row["layout_replay_match"]:
            raise ValueError("executed_layout_mismatch:" + str(directory))
        movements = [
            {key: call[key] for key in ("method", "args", "result", "sim_steps")}
            for call in calls
            if call["method"] != "observe"
        ]
        movement_sha = hashlib.sha256(
            json.dumps(movements, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        timers = (
            jsonl(directory / "primitive_timing.jsonl")
            if (directory / "primitive_timing.jsonl").is_file()
            else []
        )
        output.append(
            dict(
                record=row,
                movement_sha256=movement_sha,
                movement_calls=len(movements),
                primitive_seconds={
                    method: sum(
                        item["elapsed_seconds"] for item in timers if item["method"] == method
                    )
                    for method in sorted({item["method"] for item in timers})
                },
                evidence=str(directory),
            )
        )
    return output


def pairs(first, second):
    a = {item["record"]["seed"]: item for item in first}
    b = {item["record"]["seed"]: item for item in second}
    output = []
    for seed in sorted(a.keys() & b.keys()):
        x, y = a[seed], b[seed]
        r, s = x["record"], y["record"]
        valid = not r["infra_failure"] and not s["infra_failure"]
        both_successful = valid and r["success"] and s["success"]
        output.append(
            dict(
                seed=seed,
                layout_match=r["layout_sha256"] == s["layout_sha256"],
                movements_exact_match=x["movement_sha256"] == y["movement_sha256"],
                original_infrastructure_failure=r["infra_failure"],
                candidate_infrastructure_failure=s["infra_failure"],
                policy_comparison_valid=valid,
                original_success=None if r["infra_failure"] else r["success"],
                candidate_success=None if s["infra_failure"] else s["success"],
                original_primitive_calls=r["primitive_calls"],
                candidate_primitive_calls=s["primitive_calls"],
                original_remote_wall_seconds=r["remote_wall_seconds"],
                candidate_remote_wall_seconds=s["remote_wall_seconds"],
                candidate_over_original_remote_wall=s["remote_wall_seconds"]
                / r["remote_wall_seconds"]
                if both_successful
                else None,
                original_primitive_seconds=x["primitive_seconds"],
                candidate_primitive_seconds=y["primitive_seconds"],
            )
        )
    return output


def full_costs(root, comparisons):
    output = {}
    for commands_path in sorted(root.glob("**/commands.json")):
        directory = commands_path.parent
        if (directory / "cold").is_dir() and (directory / "resident").is_dir():
            original, candidate, eligibility = "cold", "resident", "eligible"
        elif (directory / "original").is_dir() and (directory / "candidate").is_dir():
            original, candidate, eligibility = "original", "candidate", "eligible"
        elif (directory / "original").is_dir() and (directory / "projection").is_dir():
            original, candidate, eligibility = "original", "projection", "valid_layout"
        elif (directory / "original").is_dir() and (directory / "capture_reuse").is_dir():
            original, candidate, eligibility = "original", "capture_reuse", "valid_layout"
        elif (directory / "original").is_dir() and (directory / "head_capture").is_dir():
            original, candidate, eligibility = "original", "head_capture", "valid_layout"
        else:
            continue
        commands = json.loads(commands_path.read_bytes())
        plan = json.loads((directory / "plan.json").read_bytes())
        for skill in sorted({case["skill"] for case in plan["cases"]}):
            expected = sum(case[eligibility] for case in plan["cases"] if case["skill"] == skill)
            name = str(directory.relative_to(root)).replace("\\", "/")
            pair_rows = comparisons.get(name + "/" + original + "/" + skill, [])
            treatments = {}
            for treatment in (original, candidate):
                prefix = treatment + "_" + skill + "_"
                rows = [
                    row
                    for row in commands
                    if row.get("name", row.get("label", "")).startswith(prefix)
                ]
                execution = [
                    row
                    for row in rows
                    if not row.get("name", row.get("label", "")).endswith("_prepare")
                ]
                treatments[treatment] = dict(
                    execution_commands=len(execution),
                    execution_seconds=sum(row["seconds"] for row in execution),
                    preparation_seconds=sum(
                        row["seconds"]
                        for row in rows
                        if row.get("name", row.get("label", "")).endswith("_prepare")
                    ),
                    all_commands_seconds=sum(row["seconds"] for row in rows),
                    commands_successful=all(row["returncode"] == 0 for row in rows),
                )
            complete = (
                expected > 0
                and len(pair_rows) == expected
                and treatments[original]["execution_commands"] == expected
                and treatments[candidate]["execution_commands"]
                == (
                    1
                    if candidate == "resident"
                    or (candidate == "candidate" and skill in plan["resident_skills"])
                    else expected
                )
                and all(item["commands_successful"] for item in treatments.values())
            )
            result = dict(
                expected_pairs=expected,
                paired_rows=len(pair_rows),
                complete=complete,
                treatments=treatments,
            )
            if complete:
                cold, resident = treatments[original], treatments[candidate]
                valid = all(row["policy_comparison_valid"] for row in pair_rows)
                successful = valid and all(
                    row["original_success"] and row["candidate_success"] for row in pair_rows
                )
                equal = all(
                    row["movements_exact_match"] and row["layout_match"] for row in pair_rows
                )
                result.update(
                    policy_comparison_valid=valid,
                    execution_ratio=resident["execution_seconds"] / cold["execution_seconds"]
                    if successful and equal
                    else None,
                    including_preparation_ratio=resident["all_commands_seconds"]
                    / cold["all_commands_seconds"]
                    if successful and equal
                    else None,
                    all_movements_equal=equal,
                    all_successful=successful,
                )
            output[name + "/" + skill] = result
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.snapshot / "overnight_20261212"
    campaigns = {}
    for path in sorted(root.glob("**/campaign/results/episodes.jsonl")):
        campaign = path.parent.parent
        name = str(campaign.parent.relative_to(root)).replace("\\", "/")
        campaigns[name] = load_campaign(campaign)
    summaries = {}
    for name, rows in campaigns.items():
        if name.startswith("anchor_sensor_probe_"):
            summaries[name] = dict(
                measurement_only=True,
                planned_policy_episodes=0,
                policy_executed=0,
                measurement_records=len(rows),
                success=None,
            )
            continue
        valid = [item["record"] for item in rows if not item["record"]["infra_failure"]]
        summaries[name] = dict(
            attempted=len(rows),
            executed=len(valid),
            success=sum(row["success"] for row in valid),
            infrastructure_failures=len(rows) - len(valid),
            median_remote_wall_seconds=statistics.median(
                row["remote_wall_seconds"] for row in valid
            )
            if valid
            else None,
        )
    comparisons = {}
    for name in campaigns:
        if name.split("/")[-2] == "original":
            parent = root / name.rsplit("/original/", 1)[0]
            treatment = next(
                (
                    name
                    for name in ["candidate", "projection", "capture_reuse", "head_capture"]
                    if (parent / name).is_dir()
                ),
                "projection",
            )
            candidate = name.replace("/original/", "/" + treatment + "/")
        elif name.split("/")[-2] == "cold":
            candidate = name.replace("/cold/", "/resident/")
        else:
            continue
        comparisons[name] = pairs(campaigns[name], campaigns.get(candidate, []))
    receipt = dict(
        active_snapshot_not_final=True,
        campaigns=campaigns,
        summaries=summaries,
        comparisons=comparisons,
        full_process_costs=full_costs(root, comparisons),
        source=str(args.snapshot),
        timing_warning=(
            "remote_wall excludes process startup; full command times must also be compared"
        ),
    )
    (args.out / "review.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(dict(summaries=summaries, comparisons=comparisons), ensure_ascii=False))


if __name__ == "__main__":
    main()
