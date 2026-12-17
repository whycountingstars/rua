import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np


class PublicAPI:
    def __init__(self, x, y, score):
        self.x, self.y, self.score = x, y, score
        self.commanded = 1.0
        self.calls = []

    def observe(self):
        self.calls.append(["observe"])
        return {
            "ok": True,
            "roles": {
                "can": {
                    "is_can": 1,
                    "found": 1,
                    "score": self.score,
                    "position_world": [self.x, self.y, 0.8],
                }
            },
        }

    def gripper_state(self, arm):
        return {"commanded": self.commanded, "measured": 0.4, "open": self.commanded > 0.8}

    def gripper(self, arm, value):
        self.commanded = value
        self.calls.append(["gripper", arm, value])
        return True

    def move_pose(self, arm, pose):
        self.calls.append(["move_pose", arm, pose])
        return True

    def ee_pose(self, arm):
        return [0, 0, 0.9, 1, 0, 0, 0]


def world_can(x, y):
    world = np.zeros((64, 64, 3), dtype=np.float64)
    world[..., 0] = np.linspace(-0.35, 0.35, 64)[None, :]
    world[..., 1] = np.linspace(-0.2, 0.2, 64)[:, None]
    world[..., 2] = 0.74
    for row in range(12):
        for col in range(12):
            world[20 + row, 20 + col] = [
                x + (col / 11 - 0.5) * 0.07,
                y + (row / 11 - 0.5) * 0.07,
                0.855,
            ]
    return world


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cpu-deps", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    if args.cpu_deps is not None:
        sys.path.insert(0, str(args.cpu_deps.resolve()))
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import validate

    skill = args.source / "frozen_skills/move_can_pot_d885e5/skills.py"
    perception = skill.with_name("perception.py")
    ns, _ = validate.load_skills(skill.read_text(encoding="utf-8"))
    cases = []
    checks = []
    for name, x, y, score, expected in (
        ("initial_right", 0.28, 0.1, 0.01, True),
        ("initial_left", -0.28, 0.1, 0.01, True),
        ("completed_spawn_penalty", 0.18, 0.0, 0.10, False),
        ("score_exact_threshold", 0.28, 0.1, 0.05, False),
    ):
        api = PublicAPI(x, y, score)
        arm = "right" if x > 0 else "left"
        result = ns["grasp_can"](api, {"arm": arm})
        row = dict(name=name, arguments={"arm": arm}, result=result, calls=api.calls)
        cases.append(row)
        checks.append(dict(name=name, passed=result["ok"] == expected))
        checks.append(dict(name=name + "_locates_without_xy", passed=api.calls[0] == ["observe"]))
        checks.append(
            dict(
                name=name + "_expected_motion",
                passed=any(call[0] == "move_pose" for call in api.calls) == expected,
            )
        )
    detect_cases = []
    current_world = None

    def points(*_):
        return current_world

    detect = validate.load_perception(perception.read_text(encoding="utf-8"), points)
    rgb = np.zeros((64, 64, 3), dtype=np.uint8)
    for name, x, y, expected in (
        ("spawn_right", 0.28, 0.10, True),
        ("target_right", 0.18, 0.0, False),
        ("spawn_left", -0.28, 0.10, True),
        ("target_left", -0.18, 0.0, False),
        ("target_edge_accepted", 0.198, 0.034, True),
    ):
        current_world = world_can(x, y)
        components, table = detect(rgb, np.zeros((64, 64)), {})
        can = components[0]
        detect_cases.append(dict(name=name, x=x, y=y, table_z=table, prediction=can))
        checks.append(
            dict(name=name + "_strict_acceptance", passed=(can["score"] < 0.05) == expected)
        )
    payload = dict(
        scope="original_frozen_source_CPU_synthetic_not_real_sensor_or_robot",
        all_passed=all(check["passed"] for check in checks),
        checks=checks,
        grasp_cases=cases,
        detect_cases=detect_cases,
        source_sha256={
            str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (skill, perception)
        },
        analytic={
            "score": "4*height_error+2*radius_error+distance_x_to_[.245,.315]"
            "+distance_y_to_[.035,.165]",
            "target_x_018_y0_position_penalty": 0.100,
            "strict_threshold": 0.05,
            "fallback_first_guess_threshold": 0.15,
            "target_band_cutoff_abs_x": 0.17,
            "limit": "detect may still find a cluster; strict locate rejects score, "
            "not a general inability of RGB-D to see a completed can",
        },
    )
    (args.out / "review.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "all_passed": payload["all_passed"],
                "checks": len(checks),
                "scores": [row["prediction"]["score"] for row in detect_cases],
            }
        )
    )
    if not payload["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
