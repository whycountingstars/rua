import argparse
import hashlib
import json
import tarfile
from collections import defaultdict
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def jsonl(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def movement(calls):
    return [
        {key: call[key] for key in ("method", "args", "result", "sim_steps")}
        for call in calls
        if call["method"] != "observe"
    ]


def first_attempts(items):
    grouped = defaultdict(list)
    for item in items:
        grouped[item["row"]["seed"]].append(item)
    return {
        seed: sorted(values, key=lambda value: value["row"]["started_at"])[0]
        for seed, values in grouped.items()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    expected = load(args.receipt)
    if args.archive.stat().st_size != expected["bytes"]:
        payload = dict(
            status="incomplete_archive_no_audit",
            actual_bytes=args.archive.stat().st_size,
            expected_bytes=expected["bytes"],
        )
        (args.out / "review.json").write_text(json.dumps(payload), encoding="utf-8")
        print(json.dumps(payload))
        return
    data = args.archive.read_bytes()
    if sha(data) != expected["sha256"]:
        raise ValueError("archive_sha_mismatch")
    extracted = args.out / "extracted"
    extracted.mkdir()
    checks = []

    def check(name, passed, detail=None):
        checks.append(dict(name=name, passed=bool(passed), detail=detail))

    with tarfile.open(args.archive) as archive:
        names = archive.getnames()
        if len(set(names)) != len(names):
            raise ValueError("duplicate_archive_member")
        manifest = json.load(archive.extractfile("manifest.json"))
        wanted = {item["path"] for item in manifest["files"]}
        if set(names) != wanted | {"manifest.json"}:
            raise ValueError("manifest_member_mismatch")
        for item in manifest["files"]:
            member = archive.getmember(item["path"])
            if not member.isfile():
                raise ValueError("nonregular_evidence_file")
            content = archive.extractfile(member).read()
            if sha(content) != item["sha256"] or len(content) != item["bytes"]:
                raise ValueError("member_hash_or_size_mismatch:" + item["path"])
            target = (extracted / item["path"]).resolve()
            if not target.is_relative_to(extracted.resolve()):
                raise ValueError("archive_path_escape")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    check("archive_and_all_member_hashes", True, dict(files=len(wanted), sha256=sha(data)))
    root = extracted / "overnight_20261212"
    campaigns, observations, source_files = {}, [], {}
    incomplete_evidence = []
    for ledger in sorted(root.glob("**/campaign/results/episodes.jsonl")):
        campaign = ledger.parent.parent
        key = campaign.parent.relative_to(root).as_posix()
        previous, items = None, []
        for raw in ledger.read_bytes().splitlines():
            if not raw.strip():
                continue
            row = json.loads(raw)
            label = key + "/" + row["episode_id"]
            check(label + ":ledger_chain", row["chain_prev"] == previous)
            previous = sha(raw)
            evidence = campaign / "evidence" / row["episode_id"]
            if not (evidence / "episode.json").exists():
                check(label + ":evidence_row", False, "ledger_row_missing_episode_evidence")
                incomplete_evidence.append(
                    dict(
                        campaign=key,
                        seed=row["seed"],
                        episode_id=row["episode_id"],
                        status="unknown_missing_episode_evidence",
                        raw_ledger_row=row,
                    )
                )
                items.append(
                    dict(
                        row=row,
                        movements=None,
                        observation_results=[],
                        projections=[],
                        primitive_seconds={},
                        trace_evidence_complete=False,
                    )
                )
                continue
            check(label + ":evidence_row", load(evidence / "episode.json") == row)
            calls = jsonl(evidence / "calls.jsonl") if (evidence / "calls.jsonl").exists() else []
            check(
                label + ":calls",
                len(calls) == row["primitive_calls"]
                and [call["i"] for call in calls] == list(range(len(calls))),
            )
            ticks = [call["sim_steps"] for call in calls]
            check(label + ":physical_ticks", ticks == sorted(ticks))
            if not row["infra_failure"]:
                check(label + ":replayed_layout", row["layout_replay_match"] is True)
            trace = movement(calls)
            timers = (
                jsonl(evidence / "primitive_timing.jsonl")
                if (evidence / "primitive_timing.jsonl").exists()
                else []
            )
            if timers:
                check(
                    label + ":timer_count",
                    len(timers) == len(calls),
                    dict(timers=len(timers), calls=len(calls)),
                )
            assignment, projections = [], []
            for call in calls:
                if call["method"] == "observe":
                    result = call["result"]
                    assignment.append(result)
                    observations.append(
                        dict(
                            campaign=key,
                            seed=row["seed"],
                            i=call["i"],
                            source=result.get("role_assignment_source"),
                            roles=result.get("roles"),
                        )
                    )
            for path in sorted(evidence.glob("observation_*/projection.json")):
                projections.append(load(path))
            items.append(
                dict(
                    row=row,
                    movements=trace,
                    observation_results=assignment,
                    projections=projections,
                    trace_evidence_complete=(
                        load(evidence / "episode.json") == row
                        and len(calls) == row["primitive_calls"]
                        and [call["i"] for call in calls] == list(range(len(calls)))
                    ),
                    primitive_seconds={
                        method: sum(
                            item["elapsed_seconds"] for item in timers if item["method"] == method
                        )
                        for method in {item["method"] for item in timers}
                    },
                )
            )
        campaigns[key] = items
        for path in sorted((campaign.parent / "runtime").glob("*.py")):
            original = args.source / "runtime" / path.name
            source_files[path.relative_to(extracted).as_posix()] = sha(path.read_bytes())
            check(
                key + ":runtime:" + path.name,
                original.exists() and path.read_bytes() == original.read_bytes(),
            )
        skill = campaign.parent.name
        for candidate in (campaign / "candidates").iterdir():
            for name in ("skills.py", "perception.py", "SKILL.md", "MANIFEST.json"):
                path = candidate / name
                original = args.source / "frozen_skills" / skill / name
                if path.exists() and original.exists():
                    check(
                        key + ":frozen:" + candidate.name + ":" + name,
                        path.read_bytes() == original.read_bytes(),
                    )
    summaries = {}
    for key, items in campaigns.items():
        rows = [item["row"] for item in items]
        measurement_only = key.startswith("anchor_sensor_probe_")
        summaries[key] = dict(
            evaluation_scope="measurement_only_no_policy_score" if measurement_only else "episode",
            policy_score_eligible=not measurement_only,
            attempts=len(rows),
            distinct_seeds=len({row["seed"] for row in rows}),
            policy_executed=0
            if measurement_only
            else sum(not row["infra_failure"] for row in rows),
            native_true=sum(row["official_success"] is True for row in rows),
            native_true_with_complete_trace=sum(
                item["row"]["official_success"] is True and item["trace_evidence_complete"]
                for item in items
            ),
            native_false=sum(row["official_success"] is False for row in rows),
            native_unknown=sum(row["official_success"] is None for row in rows),
            infra=sum(row["infra_failure"] for row in rows),
            incomplete_episode_evidence=sum(not item["trace_evidence_complete"] for item in items),
            all_attempt_remote_wall_seconds=sum(row["remote_wall_seconds"] for row in rows),
            primitive_calls=sum(row["primitive_calls"] for row in rows),
        )
    paired = {}
    pair_keys = set()

    def pair_names(key):
        parts = key.rsplit("/", 2)
        if len(parts) != 3:
            return None
        branch, treatment, skill = parts
        if treatment in {"cold", "resident"}:
            left, right = "cold", "resident"
        elif treatment == "head_capture" or (
            treatment == "original" and branch.startswith("head_capture_")
        ):
            left, right = "original", "head_capture"
        elif treatment == "capture_reuse" or (
            treatment == "original" and branch.startswith("capture_reuse_")
        ):
            left, right = "original", "capture_reuse"
        elif treatment in {"original", "projection", "candidate"}:
            left = "original"
            right = (
                "candidate"
                if treatment == "candidate"
                or (branch + "/candidate/" + skill in campaigns or "selective" in branch)
                else "projection"
            )
        else:
            return None
        return branch + "/" + left + "/" + skill, branch + "/" + right + "/" + skill

    for key in campaigns:
        if names := pair_names(key):
            pair_keys.add(names)
    for key, candidate in sorted(pair_keys):
        originals = first_attempts(campaigns.get(key, []))
        candidates = first_attempts(campaigns.get(candidate, []))
        pairs = []
        for seed in sorted(originals.keys() | candidates.keys()):
            a, b = originals.get(seed), candidates.get(seed)
            if a is None or b is None:
                pairs.append(
                    dict(
                        seed=seed,
                        status="unpaired_retained",
                        original=a is not None,
                        candidate=b is not None,
                    )
                )
                continue
            x, y = a["row"], b["row"]
            same = (
                a["movements"] == b["movements"]
                if (a["trace_evidence_complete"] and b["trace_evidence_complete"])
                else None
            )
            both_native = x["official_success"] is True and y["official_success"] is True
            pairs.append(
                dict(
                    seed=seed,
                    status="paired_first_attempts",
                    layout_equal=x["layout_sha256"] == y["layout_sha256"],
                    native_original=x["official_success"],
                    native_candidate=y["official_success"],
                    infra_original=x["infra_failure"],
                    infra_candidate=y["infra_failure"],
                    movements_exact=same,
                    original_movement_count=len(a["movements"])
                    if a["movements"] is not None
                    else None,
                    candidate_movement_count=len(b["movements"])
                    if b["movements"] is not None
                    else None,
                    successful_remote_wall_ratio=y["remote_wall_seconds"] / x["remote_wall_seconds"]
                    if both_native and x["remote_wall_seconds"] > 0
                    else None,
                    original_observe_seconds=a["primitive_seconds"].get("observe"),
                    candidate_observe_seconds=b["primitive_seconds"].get("observe"),
                )
            )
            check(key + f":paired_layout:{seed}", x["layout_sha256"] == y["layout_sha256"])
        paired[key] = pairs
    command_costs = {}
    paired_full_costs = {}
    for path in sorted(root.glob("**/commands.json")):
        branch = path.parent.relative_to(root).as_posix()
        commands = load(path)
        command_costs[branch] = dict(
            all_command_seconds=sum(item["seconds"] for item in commands),
            commands=len(commands),
            failed_commands=[item for item in commands if item["returncode"] != 0],
            treatment_totals={
                treatment: sum(
                    item["seconds"]
                    for item in commands
                    if item.get("name", item.get("label", "")).startswith(treatment + "_")
                )
                for treatment in [
                    "cold",
                    "resident",
                    "original",
                    "projection",
                    "candidate",
                    "capture_reuse",
                    "head_capture",
                ]
            },
            preparation_seconds=sum(
                item["seconds"]
                for item in commands
                if item.get("name", item.get("label", "")).endswith("_prepare")
            ),
        )
        plan_file = path.parent / "plan.json"
        plan = load(plan_file) if plan_file.exists() else {}
        for key, pairs in paired.items():
            pair_branch, treatment, skill = key.rsplit("/", 2)
            if pair_branch != branch:
                continue
            other = pair_names(key)[1].rsplit("/", 2)[1]
            cases = [item for item in plan.get("cases", []) if item["skill"] == skill]
            eligible = [
                item["seed"]
                for item in cases
                if item.get("eligible", item.get("valid_layout", False))
            ]
            expected_seeds = sorted(eligible) if cases else None
            complete = (
                bool(expected_seeds)
                and expected_seeds == sorted(item["seed"] for item in pairs)
                and all(item["status"] == "paired_first_attempts" for item in pairs)
            )
            costs = {}
            for name in (treatment, other):
                prefix = name + "_" + skill
                chosen = [
                    item
                    for item in commands
                    if (label := item.get("name", item.get("label", ""))) == prefix
                    or label.startswith(prefix + "_")
                ]
                preparation = [
                    item
                    for item in chosen
                    if item.get("name", item.get("label", "")).endswith("_prepare")
                ]
                execution = [item for item in chosen if item not in preparation]
                costs[name] = dict(
                    execution_seconds=sum(item["seconds"] for item in execution),
                    preparation_seconds=sum(item["seconds"] for item in preparation),
                    total_seconds=sum(item["seconds"] for item in chosen),
                    commands=len(chosen),
                    failed_commands=[item for item in chosen if item["returncode"] != 0],
                )
            a, b = costs[treatment], costs[other]
            equal = complete and all(item.get("movements_exact") is True for item in pairs)
            layouts_equal = complete and all(item.get("layout_equal") is True for item in pairs)
            successful = complete and all(
                item.get("native_original") is True
                and item.get("native_candidate") is True
                and not item.get("infra_original")
                and not item.get("infra_candidate")
                for item in pairs
            )
            qualified = bool(
                equal
                and layouts_equal
                and successful
                and not a["failed_commands"]
                and not b["failed_commands"]
            )
            paired_full_costs[key] = dict(
                expected_eligible_seeds=expected_seeds,
                invalid_layout_seeds=[
                    item["seed"] for item in cases if item["seed"] not in eligible
                ],
                not_yet_recorded_seeds=sorted(set(eligible) - {item["seed"] for item in pairs}),
                complete=complete,
                movements_exact=equal if complete else None,
                layouts_equal=layouts_equal if complete else None,
                all_native_success=successful if complete else None,
                qualified_equal_success_speed_comparison=qualified,
                treatments=costs,
                execution_ratio=b["execution_seconds"] / a["execution_seconds"]
                if qualified and a["execution_seconds"] and b["execution_seconds"]
                else None,
                with_preparation_ratio=b["total_seconds"] / a["total_seconds"]
                if qualified and a["total_seconds"] and b["total_seconds"]
                else None,
                raw_all_attempt_execution_cost_ratio=b["execution_seconds"] / a["execution_seconds"]
                if complete and a["execution_seconds"] and b["execution_seconds"]
                else None,
                common_layout_materialization_included=False,
                note="Includes child startup/exit; common layout cost is separate",
            )
    plan_coverage = []
    baseline_plan = root / "baseline_v1/plan.json"
    if baseline_plan.exists():
        plan = load(baseline_plan)
        check("baseline_plan_frozen", plan.get("plan_frozen_before_results") is True)
        check(
            "baseline_invalid_layouts_not_replaced",
            plan.get("no_replacement_for_invalid_layouts") is True,
        )
        for skill in plan["tasks"]:
            campaign_items = campaigns.get("baseline_v1/" + skill, [])
            for seed in plan["seeds"]:
                attempts = [item["row"] for item in campaign_items if item["row"]["seed"] == seed]
                status = "recorded_attempt" if attempts else "not_yet_recorded_in_active_snapshot"
                failure = None
                log = root / "baseline_v1" / f"{skill}_{seed}_materialize.log"
                if log.exists():
                    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                        if line.startswith("{"):
                            try:
                                event = json.loads(line)
                            except ValueError:
                                continue
                            if event.get("status") == "failed":
                                failure = event
                if not attempts and failure:
                    status = "layout_preparation_failed_zero_policy_episode"
                plan_coverage.append(
                    dict(
                        skill=skill,
                        seed=seed,
                        status=status,
                        attempts=len(attempts),
                        preparation_failure=failure,
                    )
                )
    output = dict(
        status="audited_active_snapshot_incomplete_episode_evidence"
        if incomplete_evidence
        else "audited_active_snapshot_not_final",
        expected_archive=expected,
        archive_sha256=sha(data),
        manifest_active=manifest.get("active_snapshot_not_claimed_final"),
        checks=checks,
        all_checks_passed=all(item["passed"] for item in checks),
        campaigns=campaigns,
        incomplete_evidence=incomplete_evidence,
        summaries=summaries,
        first_attempt_pairs=paired,
        command_costs=command_costs,
        paired_full_process_costs=paired_full_costs,
        baseline_planned_case_coverage=plan_coverage,
        observations=observations,
        runtime_source_hashes=source_files,
        limitations=[
            "Active snapshot can omit not-yet-completed or partially written episodes",
            "Remote wall is not outer process time; command totals include all recorded failures",
            "Repeated seed attempts retained; only first attempt used in primary pairs",
            "No complete-task visual acceptance or generalization inferred from native success",
        ],
    )
    (args.out / "review.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            dict(
                status=output["status"],
                checks=len(checks),
                all_checks_passed=output["all_checks_passed"],
                summaries=summaries,
                pairs=paired,
                command_costs=command_costs,
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
