import argparse
import ast
import hashlib
import json
import tarfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with tarfile.open(args.archive) as tar:
        member = next(m for m in tar if m.name.endswith("/envs/move_can_pot.py"))
        raw = tar.extractfile(member).read()
    tree = ast.parse(raw.decode())
    cls = next(x for x in tree.body if isinstance(x, ast.ClassDef))
    node = next(x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == "check_success")
    namespace = {
        "np": np,
        "t3d": SimpleNamespace(euler=SimpleNamespace(quat2euler=lambda q: [np.pi / 2, 0, 0])),
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<exact_official>", "exec"), namespace)
    cases = []

    def evaluate(name, arm, offset, can_y, expected, x_distance=0.18, z=0.74, opened=True):
        pot = SimpleNamespace(get_pose=lambda: SimpleNamespace(p=np.array([0, offset, 0.78])))
        sign = -1 if arm == "left" else 1
        can = SimpleNamespace(
            get_pose=lambda: SimpleNamespace(
                p=np.array([sign * x_distance, can_y, z]), q=[1, 0, 0, 0]
            )
        )
        task = SimpleNamespace(
            pot=pot,
            can=can,
            arm_tag=arm,
            orig_z=0.78,
            robot=SimpleNamespace(
                is_left_gripper_open=lambda: opened, is_right_gripper_open=lambda: opened
            ),
        )
        actual = bool(namespace["check_success"](task))
        cases.append(
            dict(
                name=name,
                arm=arm,
                pot_y=offset,
                can_y=can_y,
                expected=expected,
                actual=actual,
                passed=actual == expected,
            )
        )

    for arm in ("left", "right"):
        for offset in (0, -0.06, 0.06):
            evaluate(f"old_target_{arm}_{offset}", arm, offset, 0, offset == 0)
            evaluate(f"updated_target_{arm}_{offset}", arm, offset, offset, True)
        evaluate("y_inside_35mm_" + arm, arm, 0, 0.03499, True)
        evaluate("y_at_35mm_rejected_" + arm, arm, 0, 0.035, False)
        evaluate("wrong_side_" + arm, arm, 0, 0, False, x_distance=-0.18)
        evaluate("x_at_200mm_rejected_" + arm, arm, 0, 0, False, x_distance=0.2)
        evaluate("too_high_" + arm, arm, 0, 0, False, z=0.782)
        evaluate("gripper_closed_" + arm, arm, 0, 0, False, opened=False)
    report = dict(
        scope="Exact_original_success_relation_CPU_mock_actors_fixed_valid_orientation",
        source_member=member.name,
        source_sha256=hashlib.sha256(raw).hexdigest(),
        all_passed=all(x["passed"] for x in cases),
        cases=cases,
        findings=[
            "Official task places can beside pot, not inside pot",
            "Score reads current pot pose, not precomputed target_pose",
            "Relative y error strictly below35mm; 60mm shift rejects unchanged old y",
            "No static-pose or no-contact condition beyond both grippers open",
        ],
        limitations=[
            "No simulator or policy executed",
            "Quaternion conversion mocked valid x90/y0 to isolate relational conditions",
            "Native success is not a stronger release/contact/stability guarantee",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "move_can_pot_original.py").write_bytes(raw)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(cases), passed=report["all_passed"])))
    if not report["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
