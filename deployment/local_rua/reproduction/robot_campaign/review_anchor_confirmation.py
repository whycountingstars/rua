import argparse
import hashlib
import json
import math
from pathlib import Path

from anchor_rebinding_policy import rebind
from review_overnight import jsonl, load_campaign


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apparatus_review(path, offset, gate):
    if not path.is_file():
        return dict(present=False, passed=False)
    x = json.loads(path.read_bytes())
    delta = [b - a for a, b in zip(x["pot_before"], x["pot_after"], strict=True)]
    qa, qb = x["pot_quaternion_before"], x["pot_quaternion_after"]
    cosine = abs(sum(a * b for a, b in zip(qa, qb, strict=True)))
    cosine /= math.sqrt(sum(a * a for a in qa) * sum(b * b for b in qb))
    angle = math.degrees(2 * math.acos(min(1.0, cosine)))
    checks = dict(
        evaluation_only=x["evaluation_only"] and x["never_returned_to_policy"],
        y=abs(delta[1] - offset) <= gate["apparatus_actual_y_error_max_m"],
        x=abs(delta[0]) <= 0.003,
        z=abs(delta[2]) <= 0.003,
        can=math.dist(x["can_before"], x["can_after"]) <= gate["apparatus_can_translation_max_m"],
        rotation=angle <= gate["apparatus_pot_rotation_max_degrees"],
        settle=x["settle_seconds"] == 0.2 and x["steps_after"] - x["steps_before"] == 50,
    )
    return dict(present=True, passed=all(checks.values()), checks=checks, displacement=delta)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    root = args.snapshot / "overnight_20261212/anchor_confirmation_v1"
    plan = json.loads((args.delivery / "manifest.json").read_bytes())
    remote_delivery = args.snapshot / "anchor_confirmation_delivery_v1"
    closure = {
        name: (remote_delivery / name).is_file()
        and sha(remote_delivery / name) == expected == sha(args.delivery / name)
        for name, expected in plan["files_sha256"].items()
    }
    closure["manifest"] = (remote_delivery / "manifest.json").is_file() and sha(
        remote_delivery / "manifest.json"
    ) == sha(args.delivery / "manifest.json")
    coverage_path = root / "layout_coverage.json"
    layouts = (
        {x["seed"]: x for x in json.loads(coverage_path.read_bytes())}
        if coverage_path.is_file()
        else {}
    )
    commands_path = root / "commands.json"
    commands = json.loads(commands_path.read_bytes()) if commands_path.is_file() else []
    command_by_label = {x["label"]: x for x in commands}
    rows = []
    for offset_name, offset in zip(plan["offset_names"], plan["offsets_y"], strict=True):
        for arm in plan["arms"]:
            campaign = root / offset_name / arm / "campaign"
            actual = (
                {x["record"]["seed"]: x for x in load_campaign(campaign)}
                if (campaign / "results/episodes.jsonl").is_file()
                else {}
            )
            for seed in plan["seeds"]:
                item = actual.get(seed)
                row = dict(seed=seed, offset_y=offset, offset_name=offset_name, arm=arm)
                row["layout_valid"] = layouts.get(seed, {}).get("valid_layout")
                command = command_by_label.get(f"{offset_name}_{arm}_{seed}")
                row["command"] = (
                    {k: command[k] for k in ("returncode", "seconds")} if command else None
                )
                if item is None:
                    row.update(observed=False, native_success=None, status="pending_or_unknown")
                    rows.append(row)
                    continue
                record = item["record"]
                evidence = Path(item["evidence"])
                calls = jsonl(evidence / "calls.jsonl")
                observes = [x for x in calls if x["method"] == "observe"]
                apparatus = apparatus_review(
                    evidence / "apparatus_evaluation_only.json", offset, plan["observability_gate"]
                )
                sensor = None
                if arm != "original" and len(observes) >= 2:
                    _, sensor = rebind(
                        {"ok": True, "target_x": 0, "target_y": 0},
                        observes[0]["result"],
                        observes[1]["result"],
                    )
                    if sensor["status"] == "measured" and apparatus["present"]:
                        sensor["displacement_error"] = [
                            abs(a - b)
                            for a, b in zip(sensor["delta"], apparatus["displacement"], strict=True)
                        ]
                row.update(
                    observed=True,
                    status="unknown" if record["infra_failure"] else "policy_result",
                    infrastructure_failure=record["infra_failure"],
                    native_success=None if record["infra_failure"] else record["official_success"],
                    layout_sha256=record["layout_sha256"],
                    layout_matches_reference=record["layout_sha256"]
                    == layouts.get(seed, {}).get("layout_sha256"),
                    layout_replay_match=record["layout_replay_match"],
                    primitive_calls=record["primitive_calls"],
                    observation_calls=len(observes),
                    movement_calls=item["movement_calls"],
                    movement_sha256=item["movement_sha256"],
                    remote_wall_seconds=record["remote_wall_seconds"],
                    safety_events=record["safety_events"],
                    failure_class=record["failure_class"],
                    self_report=record["self_report"],
                    apparatus=apparatus,
                    sensor_replayed_from_public_observations=sensor,
                    record_sha256=sha(evidence / "episode.json"),
                )
                rows.append(row)
    cells = []
    for offset in plan["offsets_y"]:
        for arm in plan["arms"]:
            group = [x for x in rows if x["offset_y"] == offset and x["arm"] == arm]
            valid = [x for x in group if x["status"] == "policy_result"]
            measured_commands = [x["command"] for x in valid if x["command"]]
            cells.append(
                dict(
                    offset_y=offset,
                    arm=arm,
                    planned=len(group),
                    policy_results=len(valid),
                    successes=sum(x["native_success"] is True for x in valid),
                    failures=sum(x["native_success"] is False for x in valid),
                    unknown_or_pending=len(group) - len(valid),
                    apparatus_pass=sum(x["apparatus"]["passed"] for x in valid),
                    child_seconds=sum(x["seconds"] for x in measured_commands),
                    measured_child_commands=len(measured_commands),
                    primitive_calls=sum(x["primitive_calls"] for x in valid),
                    observation_calls=sum(x["observation_calls"] for x in valid),
                )
            )
    paired = []
    for case in plan["cases"]:
        group = {
            x["arm"]: x
            for x in rows
            if x["seed"] == case["seed"] and x["offset_y"] == case["offset_y"]
        }
        complete = all(x["status"] == "policy_result" for x in group.values())
        paired.append(
            dict(
                seed=case["seed"],
                offset_y=case["offset_y"],
                three_policy_results=complete,
                apparatus_all_pass=complete
                and all(x["apparatus"]["passed"] for x in group.values()),
                success_by_arm={arm: x["native_success"] for arm, x in group.items()},
                child_seconds_by_arm={
                    arm: x["command"]["seconds"] if x["command"] else None
                    for arm, x in group.items()
                },
                equal_success_speed_ratio=None,
            )
        )
    report = dict(
        planned_policy_episodes=54,
        observed_rows=sum(x["observed"] for x in rows),
        finished_marker=(root / "finished.json").is_file(),
        all_planned_results_observed=all(x["observed"] for x in rows),
        source_closure=closure,
        cells=cells,
        paired=paired,
        rows=rows,
        preparation_commands=[x for x in commands if x["label"].endswith("_prepare")],
        materialization_commands=[x for x in commands if x["label"].endswith("_materialize")],
        no_postselection_for_sensor_or_apparatus_failure=True,
        artificial_before_grasp_60mm_stress_not_LOGIV_paper_condition=True,
        repeated_offsets_share_seed_no_independent_18_layout_claim=True,
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ["observed_rows", "finished_marker", "cells"]}))


if __name__ == "__main__":
    main()
