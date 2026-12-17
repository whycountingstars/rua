import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def observation(y=-0.02):
    return dict(
        ok=True,
        roles=dict(
            arbitrary_can=dict(
                is_can=1.0,
                found=1.0,
                point_count=100,
                position_world=[0.3, 0.12, 0.8],
                xyxy=[10, 20, 60, 90],
                score=0.001,
                radius=0.035,
                top_z=0.855,
            ),
            arbitrary_pot=dict(
                is_can=0.0,
                found=1.0,
                point_count=100,
                position_world=[0.0, y, 0.82],
                xyxy=[80, 40, 200, 150],
            ),
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((args.delivery / "manifest.json").read_bytes())
    checks = []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    for name, expected in manifest["files_sha256"].items():
        check(
            "frozen_source:" + name,
            hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() == expected,
        )
    check("six_measurement_probes", manifest["planned_probes"] == 6)
    check("old_development_only", manifest["seeds"] == [110001, 110002])
    policy = module("B_frozen_anchor_policy", args.delivery / "anchor_rebinding_policy.py")
    tree = ast.parse((args.delivery / "anchor_rebinding_policy.py").read_text("utf-8"))
    imports = [n.names[0].name for n in ast.walk(tree) if isinstance(n, ast.Import)]
    check("pure_policy_imports_math_only", imports == ["math"])
    check(
        "no_policy_private_attribute_access",
        not any(isinstance(n, ast.Attribute) and n.attr.startswith("_") for n in ast.walk(tree)),
    )
    check(
        "pure_rebind_sensor_only_signature",
        list(__import__("inspect").signature(policy.rebind).parameters)
        == ["info", "before", "after"],
    )
    before, after = observation(), observation(0.04)
    info = dict(ok=True, target_x=0.18, target_y=0.0, arm="right")
    result, evidence = policy.rebind(info, before, after)
    check("y_delta_rebound", result["target_y"] == 0.06)
    check(
        "x_and_other_fields_preserved",
        {k: v for k, v in result.items() if k != "target_y"}
        == {k: v for k, v in info.items() if k != "target_y"},
    )
    check(
        "inputs_unmodified",
        before == observation() and after == observation(0.04) and info["target_y"] == 0,
    )
    for target, value in (("target_x", None), ("target_y", True), ("target_y", float("nan"))):
        invalid = dict(info, **{target: value})
        check(
            "invalid_original_target:" + repr(value),
            policy.rebind(invalid, before, after)[0] is None,
        )
    malformed = []
    for field, values in {
        "is_can": [True, None, 0.5, float("nan")],
        "found": [0, None, float("nan")],
        "point_count": [True, 29, 30.5, None],
        "position_world": [[], [0, 0], [0, 0, float("inf")], [0, True, 0]],
        "xyxy": [[], [0, 0, 0, 1], [0, 0, 1, -1], [True, 0, 4, 4]],
    }.items():
        for value in values:
            invalid = copy.deepcopy(before)
            invalid["roles"]["arbitrary_pot"][field] = value
            malformed.append((field + ":" + repr(value), invalid))
    for label, invalid in malformed:
        check("malformed_sensor_unknown:" + label, policy.rebind(info, invalid, after)[0] is None)
    for label, mutate in (
        ("duplicate_pot", lambda x: x["roles"]["arbitrary_can"].update(is_can=0.0)),
        ("duplicate_can", lambda x: x["roles"]["arbitrary_pot"].update(is_can=1.0)),
        ("third_component", lambda x: x["roles"].update(extra=x["roles"]["arbitrary_pot"])),
        ("failed_observation", lambda x: x.update(ok=False)),
    ):
        invalid = copy.deepcopy(before)
        mutate(invalid)
        check(label, policy.rebind(info, invalid, after)[0] is None)
    for label, field in (("large_xy", [0.0, 0.2, 0.82]), ("large_z", [0.0, 0.04, 0.9])):
        invalid = observation()
        invalid["roles"]["arbitrary_pot"]["position_world"] = field
        check(label + "_unknown", policy.rebind(info, before, invalid)[0] is None)
    contaminated = copy.deepcopy(after)
    contaminated.update(apparatus_delta=999, official_success=True, oracle_pose=[999, 999, 999])
    check(
        "unused_privileged_fields_do_not_change_result",
        policy.rebind(info, before, contaminated) == (result, evidence),
    )
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import validate

    original_load = validate.load_skills
    code = (args.source / "frozen_skills/move_can_pot_d885e5/skills.py").read_text("utf-8")
    reference, _ = original_load(code)
    traces = {}
    for arm in ("original", "observe_control", "rebind", "sensor_probe"):
        events = []

        class SensorAPI:
            def __init__(self):
                self._t, self._out = object(), args.out
                self.count = 0

            def observe(self, events=events):
                self.count += 1
                events.append("saved_observe:" + str(self.count))
                return copy.deepcopy(before if self.count == 1 else after)

        api_module = ModuleType("api")
        api_module.API = SensorAPI
        apparatus = ModuleType("anchor_rebinding_apparatus")
        apparatus.translate = lambda *a, events=events, **k: events.append("apparatus")
        with patch.dict(
            sys.modules,
            {
                "api": api_module,
                "anchor_rebinding_apparatus": apparatus,
                "anchor_rebinding_policy": policy,
            },
        ):
            entry = module(
                "B_frozen_anchor_entry_" + arm, args.delivery / "anchor_rebinding_entry.py"
            )
            try:
                work = args.out / arm
                (work / "campaign").mkdir(parents=True)
                entry.install(work, arm, 0.06)
                namespace, _ = validate.load_skills(code)
                robot = SensorAPI()
                if arm == "sensor_probe":
                    probe = namespace["fallback"](robot)
                    check(
                        "probe_is_not_policy_success",
                        probe["status"] == "failed"
                        and probe["failure_code"] == "measurement_only_no_policy",
                    )
                    check("probe_two_observes_no_motion", robot.count == 2)
                else:
                    first = namespace["locate_can"](robot, {})
                    second = namespace["locate_can"](robot, {})
                    target = 0.06 if arm == "rebind" else 0.0
                    check(
                        arm + ":target_and_retry", first["target_y"] == second["target_y"] == target
                    )
                    check(arm + ":observation_cost", robot.count == (2 if arm == "original" else 3))
                    check(
                        arm + ":fallback_bytecode_unchanged",
                        namespace["fallback"].__code__.co_code
                        == reference["fallback"].__code__.co_code,
                    )
                check(
                    arm + ":apparatus_once_after_saved_observe",
                    events[:2] == ["saved_observe:1", "apparatus"]
                    and events.count("apparatus") == 1,
                )
                traces[arm] = events
            finally:
                validate.load_skills = original_load
    output = dict(
        scope="CPU_frozen_delivery_and_original_loader_with_mock_sensor_and_apparatus_no_simulation",
        manifest_sha256=hashlib.sha256((args.delivery / "manifest.json").read_bytes()).hexdigest(),
        checks=checks,
        all_checks_passed=all(x["passed"] for x in checks),
        fixture_event_traces=traces,
        limitations=[
            "No actual SAPIEN root pose, stability, visibility, score or remote source established",
            "Finished runner marker does not establish successful probes; inspect every raw result",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                checks=len(checks),
                passed=output["all_checks_passed"],
                failed=[x for x in checks if not x["passed"]],
            )
        )
    )


if __name__ == "__main__":
    main()
