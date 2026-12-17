import argparse
import ast
import copy
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import anchor_rebinding_apparatus as apparatus
import anchor_rebinding_entry as entry
import anchor_rebinding_policy as policy


def observation(y=0.0):
    return {
        "ok": True,
        "roles": {
            "r0": {
                "is_can": 1.0,
                "found": 1.0,
                "point_count": 100,
                "position_world": [0.28, 0.1, 0.8],
                "xyxy": [10, 20, 30, 40],
                "score": 0.01,
                "radius": 0.035,
                "top_z": 0.855,
            },
            "r1": {
                "is_can": 0.0,
                "found": 1.0,
                "point_count": 100,
                "position_world": [0.001, y, 0.8],
                "xyxy": [30, 40, 50, 60],
            },
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    root = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(root / "external/repro_sources/B_CompileOnce/runtime"))
    import validate

    checks = []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))
        if not value:
            raise AssertionError(name)

    try:
        initial = observation()
        info = dict(ok=True, arm="right", can_x=0.28, can_y=0.1, target_x=0.18, target_y=0)
        for y in [0, -0.06, 0.06]:
            rebound, record = policy.rebind(info, initial, observation(y))
            check(
                "delta_" + str(y),
                rebound["target_y"] == y
                and rebound["target_x"] == 0.18
                and record["status"] == "measured",
            )
        mutations = [
            ("duplicate_pot", lambda x: x["roles"]["r0"].update(is_can=0.0)),
            ("missing_pot", lambda x: x["roles"].pop("r1")),
            ("nan", lambda x: x["roles"]["r1"].update(position_world=[0, float("nan"), 0.8])),
            ("bool_position", lambda x: x["roles"]["r1"].update(position_world=[0, True, 0.8])),
            ("low_count", lambda x: x["roles"]["r1"].update(point_count=29)),
            ("bad_box", lambda x: x["roles"]["r1"].update(xyxy=[0, 0, 0, 2])),
            ("failed_observe", lambda x: x.update(ok=False)),
            ("missing_found", lambda x: x["roles"]["r1"].pop("found")),
            ("overscope", lambda x: x["roles"]["r1"].update(position_world=[0.001, 0.101, 0.8])),
        ]
        for name, mutation in mutations:
            value = copy.deepcopy(initial)
            mutation(value)
            rebound, record = policy.rebind(info, initial, value)
            check("reject_" + name, rebound is None and record["status"] == "unknown")
        original_load = validate.load_skills
        skill_path = root / "external/repro_sources/B_CompileOnce/frozen_skills"
        skill = (skill_path / "move_can_pot_d885e5/skills.py").read_text(encoding="utf-8")
        check("original_skill_sha", hashlib.sha256(skill.encode()).hexdigest() == entry.SKILL_SHA)
        for arm in ["original", "observe_control", "rebind", "sensor_probe"]:
            validate.load_skills = original_load
            events = []

            class Robot:
                def __init__(self):
                    self.index = 0
                    self._t, self._out = object(), args.out

                def observe(self, events=events):
                    events.append("observe")
                    result = observation(0 if self.index == 0 else 0.06)
                    self.index += 1
                    return result

            def translated(task, offset, path, events=events):
                events.append("apparatus")

            apparatus.translate = translated
            sys.modules["api"] = SimpleNamespace(API=Robot)
            work = args.out / arm
            (work / "campaign").mkdir(parents=True)
            entry.install(work, arm, 0.06)
            namespace, _ = validate.load_skills(skill)
            robot = Robot()
            if arm == "sensor_probe":
                result = namespace["fallback"](robot)
                check("probe_only_observations", events == ["observe", "apparatus", "observe"])
                check("probe_not_success", result["failure_code"] == "measurement_only_no_policy")
            else:
                result = namespace["locate_can"](robot, {})
                expected = ["observe", "apparatus"]
                if arm != "original":
                    expected.append("observe")
                check(arm + "_events", events == expected)
                check(arm + "_preserves_x", result["target_x"] == 0.18)
                check(arm + "_target_y", result["target_y"] == (0.06 if arm == "rebind" else 0))
                if arm != "original":
                    namespace["locate_can"](robot, {})
                    check(arm + "_retry_one_observe", events[-1] == "observe" and len(events) == 4)
                    check(arm + "_apparatus_once", events.count("apparatus") == 1)
        validate.load_skills = original_load
        tree = ast.parse(Path(policy.__file__).read_text(encoding="utf-8"))
        check(
            "policy_no_private_attributes",
            not any(
                isinstance(x, ast.Attribute) and x.attr.startswith("_") for x in ast.walk(tree)
            ),
        )
        names = {x.id for x in ast.walk(tree) if isinstance(x, ast.Name)}
        check(
            "policy_no_apparatus_names",
            not names.intersection({"task", "scene", "offset_y", "seed"}),
        )
        signatures = {
            x.name: [y.arg for y in x.args.args]
            for x in tree.body
            if isinstance(x, ast.FunctionDef)
        }
        check("policy_sensor_only_signature", signatures["rebind"] == ["info", "before", "after"])
    finally:
        receipt = dict(
            passed=all(x["passed"] for x in checks),
            checks=checks,
            fixture_only=True,
            simulation_executed=False,
        )
        (args.out / "review.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(dict(passed=receipt["passed"], checks=len(checks))))


if __name__ == "__main__":
    main()
