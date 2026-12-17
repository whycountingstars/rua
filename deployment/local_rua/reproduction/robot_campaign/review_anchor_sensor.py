import argparse
import hashlib
import json
import math
from pathlib import Path


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    run = args.snapshot / "overnight_20261212/anchor_sensor_probe_v1"
    manifest_path = args.delivery / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    gate = manifest["observability_gate"]
    cases = []
    for name, offset in [("zero", 0), ("minus60", -0.06), ("plus60", 0.06)]:
        work = run / name
        sensor_path = work / "campaign/anchor_sensor_decisions.jsonl"
        sensors = rows(sensor_path) if sensor_path.is_file() else []
        for index, seed in enumerate(manifest["seeds"]):
            evidence = work / f"campaign/evidence/F__fallback__reproduction__{seed}__a1"
            apparatus_path = evidence / "apparatus_evaluation_only.json"
            sensor = sensors[index] if len(sensors) > index else None
            record = dict(seed=seed, offset_y=offset, sensor=sensor, complete=False)
            if not apparatus_path.is_file() or sensor is None:
                cases.append(record)
                continue
            apparatus = json.loads(apparatus_path.read_bytes())
            actual = [
                b - a for a, b in zip(apparatus["pot_before"], apparatus["pot_after"], strict=True)
            ]
            can_move = math.dist(apparatus["can_before"], apparatus["can_after"])
            qa, qb = apparatus["pot_quaternion_before"], apparatus["pot_quaternion_after"]
            dot = abs(sum(a * b for a, b in zip(qa, qb, strict=True)))
            dot /= math.sqrt(sum(a * a for a in qa) * sum(b * b for b in qb))
            angle = math.degrees(2 * math.acos(min(1.0, dot)))
            measured = sensor.get("status") == "measured"
            error = (
                [abs(a - b) for a, b in zip(sensor["delta"], actual, strict=True)]
                if measured
                else None
            )
            calls = rows(evidence / "calls.jsonl")
            public_observations = [x for x in calls if x["method"] == "observe"]
            forbidden_motion = [x for x in calls if x["method"] != "observe"]
            observation_steps = [x["sim_steps"] for x in public_observations]
            native_records = rows(work / "campaign/results/episodes.jsonl")
            native = [x for x in native_records if x["seed"] == seed]
            checks = dict(
                measured=measured,
                exactly_two_observations=len(public_observations) == 2,
                no_policy_motion=len(forbidden_motion) == 0,
                no_infrastructure_failure=len(native) == 1 and not native[0]["infra_failure"],
                original_locate_ok=sensor["original_locate"].get("ok") is True,
                apparatus_after_first_observation=(
                    len(observation_steps) == 2
                    and observation_steps[0] == apparatus["steps_before"]
                    and observation_steps[1] == apparatus["steps_after"]
                ),
                apparatus_y_error=abs(actual[1] - offset) <= gate["apparatus_actual_y_error_max_m"],
                can_stable=can_move <= gate["apparatus_can_translation_max_m"],
                pot_rotation=angle <= gate["apparatus_pot_rotation_max_degrees"],
                sensor_xyz_error=(
                    measured
                    and all(
                        error[i] <= gate[f"displacement_{axis}_error_max_m"]
                        for i, axis in enumerate("xyz")
                    )
                ),
            )
            record.update(
                complete=True,
                actual_pot_displacement=actual,
                actual_can_translation=can_move,
                pot_rotation_degrees=angle,
                sensor_displacement_error=error,
                initial_frozen_gate_checks=checks,
                initial_frozen_gate_passed=all(checks.values()),
                later_scope_diagnostic=dict(
                    pot_uncommanded_x_within_3mm=abs(actual[0]) <= 0.003,
                    pot_uncommanded_z_within_3mm=abs(actual[2]) <= 0.003,
                ),
                apparatus_sha256=hashlib.sha256(apparatus_path.read_bytes()).hexdigest(),
            )
            cases.append(record)
    complete = len(cases) == 6 and all(x["complete"] for x in cases)
    report = dict(
        measurement_only=True,
        policy_episodes=0,
        planned_probes=6,
        complete=complete,
        all_initial_frozen_gates_passed=(
            complete and all(x["initial_frozen_gate_passed"] for x in cases)
        ),
        all_later_scope_diagnostics_passed=(
            complete and all(all(x["later_scope_diagnostic"].values()) for x in cases)
        ),
        cases=cases,
        manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        does_not_establish_policy_success_or_novelty=True,
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}))


if __name__ == "__main__":
    main()
