import argparse
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.delivery / "manifest.json").read_bytes())
    gate = manifest["observability_gate"]
    checks, cases = [], []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    remote = args.snapshot / "anchor_sensor_delivery_v1"
    check(
        "original_manifest_bytes_archived",
        (remote / "manifest.json").read_bytes() == (args.delivery / "manifest.json").read_bytes(),
    )
    for name, expected in manifest["files_sha256"].items():
        check(
            "local_and_archived_source:" + name,
            digest(args.delivery / name) == digest(remote / name) == expected,
        )
    addendum_path = remote / "scope_addendum_1309.json"
    addendum_archived = addendum_path.is_file()
    if not addendum_archived:
        addendum_path = args.delivery / "scope_addendum_1309.json"
    addendum = json.loads(addendum_path.read_bytes())
    spec = importlib.util.spec_from_file_location(
        "b_actual_anchor_policy", remote / "anchor_rebinding_policy.py"
    )
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    root = args.snapshot / "overnight_20261212/anchor_sensor_probe_v1"
    for offset, seed in itertools.product(manifest["offsets_y"], manifest["seeds"]):
        label = {0.0: "zero", -0.06: "minus60", 0.06: "plus60"}[offset]
        work = root / label / "campaign"
        evidence = work / f"evidence/F__fallback__reproduction__{seed}__a1"
        case = dict(seed=seed, offset=offset, status="unknown")
        cases.append(case)
        if not (evidence / "apparatus_evaluation_only.json").is_file():
            check(f"complete:{label}:{seed}", False)
            continue
        calls = rows(evidence / "calls.jsonl")
        sensors = rows(work / "anchor_sensor_decisions.jsonl")
        sensor = sensors[manifest["seeds"].index(seed)]
        apparatus = json.loads((evidence / "apparatus_evaluation_only.json").read_bytes())
        episodes = [row for row in rows(work / "results/episodes.jsonl") if row["seed"] == seed]
        prefix = f"{label}:{seed}:"
        check(
            prefix + "single_noninfra_measurement_episode",
            len(episodes) == 1
            and not episodes[0]["infra_failure"]
            and episodes[0]["primitive_calls"] == 2,
        )
        check(
            prefix + "exactly_two_public_observes_no_policy_motion",
            len(calls) == 2 and all(row["method"] == "observe" for row in calls),
        )
        check(
            prefix + "frozen_layout",
            digest(work / f"splits/{seed}.json") == manifest["layout_sha256"][str(seed)],
        )
        before, after = [row["result"] for row in calls]
        target, recomputed = policy.rebind(sensor["original_locate"], before, after)
        check(
            prefix + "raw_sensor_matches_policy_replay",
            target == sensor["rebound"]
            and recomputed["status"] == sensor["status"]
            and recomputed.get("delta") == sensor.get("delta"),
        )
        check(
            prefix + "measurement_scope_explicit",
            sensor["measurement_only"] is True
            and sensor["arm"] == "sensor_probe"
            and sensor["status"] == "measured",
        )
        delta = [
            b - a for a, b in zip(apparatus["pot_before"], apparatus["pot_after"], strict=True)
        ]
        error = [abs(a - b) for a, b in zip(delta, recomputed["delta"], strict=True)]
        qa, qb = apparatus["pot_quaternion_before"], apparatus["pot_quaternion_after"]
        dot = abs(sum(a * b for a, b in zip(qa, qb, strict=True)))
        cosine = dot / (math.sqrt(sum(x * x for x in qa)) * math.sqrt(sum(x * x for x in qb)))
        angle = math.degrees(2 * math.acos(min(1.0, max(0.0, cosine))))
        can_translation = math.dist(apparatus["can_before"], apparatus["can_after"])
        check(
            prefix + "sensor_xyz_errors_frozen_bounds",
            all(
                error[i] <= gate[f"displacement_{axis}_error_max_m"] for i, axis in enumerate("xyz")
            ),
        )
        check(
            prefix + "apparatus_actual_y",
            apparatus["commanded_y"] == offset
            and abs(delta[1] - offset) <= gate["apparatus_actual_y_error_max_m"],
        )
        check(
            prefix + "apparatus_can_translation",
            can_translation <= gate["apparatus_can_translation_max_m"],
        )
        check(
            prefix + "apparatus_pot_rotation", angle <= gate["apparatus_pot_rotation_max_degrees"]
        )
        check(
            prefix + "later_pot_xz_diagnostic_not_initial_preregistration",
            abs(delta[0]) <= 0.003 and abs(delta[2]) <= 0.003,
        )
        check(
            prefix + "apparatus_between_saved_observes_50_steps",
            [row["sim_steps"] for row in calls]
            == [apparatus["steps_before"], apparatus["steps_after"]]
            and apparatus["steps_after"] - apparatus["steps_before"] == 50
            and apparatus["settle_seconds"] == manifest["apparatus_settle_seconds"],
        )
        check(
            prefix + "evaluation_truth_not_policy_input",
            apparatus["evaluation_only"] is True
            and apparatus["never_returned_to_policy"] is True
            and not any("apparatus" in row["result"] for row in calls),
        )
        candidate = work / "candidates/F"
        for name in ("skills.py", "perception.py"):
            originals = list(args.source.glob(f"skills/move_can_pot_d885e5/{name}"))
            if not originals:
                originals = list(args.source.rglob(f"move_can_pot_d885e5/{name}"))
            check(
                prefix + "original_candidate_bytes:" + name,
                len(originals) == 1 and digest(candidate / name) == digest(originals[0]),
            )
        case.update(
            status="measured",
            sensor_delta=recomputed["delta"],
            actual_pot_delta=delta,
            sensor_error_m=error,
            can_translation_m=can_translation,
            pot_rotation_degrees=angle,
            raw_evidence=str(evidence),
            apparatus_sha256=digest(evidence / "apparatus_evaluation_only.json"),
        )
    check("all_six_planned_rows_retained", len(cases) == manifest["planned_probes"] == 6)
    report = dict(
        scope="six_development_sensor_probes_no_policy_score",
        planned_probes=6,
        policy_episodes=0,
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        cases=cases,
        later_scope_addendum=addendum,
        later_scope_addendum_archived=addendum_archived,
        initial_manifest_sha256=digest(args.delivery / "manifest.json"),
        limitations=[
            "Two old development layouts only",
            "No grasp/place/success-rate experiment in these probes",
            "Original initial gate and later pot x/z diagnostic remain distinct",
            "Policy replay sees archived rounded public sensor dictionaries",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"], cases=cases)))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
