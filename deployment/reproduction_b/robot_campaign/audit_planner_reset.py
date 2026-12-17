import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np


class Generator:
    def __init__(self):
        self.calls = []

    def reset(self, **kwargs):
        self.calls.append(kwargs)


class PlannerFixture:
    def __init__(self, *args, **kwargs):
        self.motion_gen, self.motion_gen_batch = Generator(), Generator()
        self.active_joints_name, self.all_joints = ["j1", "j2"], ["other", "j2", "j1"]
        self.inputs = []

    def plan_path(self, curr_joint_pos, target_gripper_pose, constraint_pose=None, arms_tag=None):
        self.inputs.append((curr_joint_pos, target_gripper_pose, constraint_pose, arms_tag))
        if arms_tag == "fixture_error":
            raise RuntimeError("original_fixture_error")
        self.last = dict(
            status="Success",
            position=np.array([[0.1, 0.2]], dtype=np.float32),
            velocity=np.array([[0.0, 0.0]], dtype=np.float32),
        )
        return self.last

    def plan_batch(
        self, curr_joint_pos, target_gripper_pose_list, constraint_pose=None, arms_tag=None
    ):
        self.inputs.append((curr_joint_pos, target_gripper_pose_list, constraint_pose, arms_tag))
        self.last = dict(
            status=np.array(["Success", "Fail"]),
            position=np.array([[[0.1, 0.2]], [[0.3, 0.4]]], dtype=np.float32),
            velocity=np.zeros((2, 1, 2), dtype=np.float32),
        )
        return self.last


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wrapper", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    names = ["measured_entry", "envs", "envs.robot", "envs.robot.planner"]
    previous = {name: sys.modules.get(name) for name in names}
    measured = ModuleType("measured_entry")
    measured._WORK = args.work.resolve()
    for name in names:
        sys.modules[name] = ModuleType(name)
    sys.modules["measured_entry"] = measured
    sys.modules["envs.robot.planner"].CuroboPlanner = PlannerFixture
    checks = []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    try:
        spec = importlib.util.spec_from_file_location("B_readonly_A_reset", args.wrapper)
        wrapper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wrapper)
        wrapper._LOG = args.out / "fixture_trace.jsonl"
        wrapper.install_reset()
        first = PlannerFixture()
        second = PlannerFixture()
        check(
            "both_generators_reset_on_each_constructor",
            all(
                generator.calls == [dict(reset_seed=True)]
                for planner in [first, second]
                for generator in [planner.motion_gen, planner.motion_gen_batch]
            ),
        )
        check(
            "planner_ids_distinct", [first._rua_planner_index, second._rua_planner_index] == [0, 1]
        )
        original_method = PlannerFixture.plan_path
        wrapper.install_reset()
        check("duplicate_install_idempotent", PlannerFixture.plan_path is original_method)
        joints = [9.0, 0.654321, 0.123456]
        pose = SimpleNamespace(p=np.array([0.1, 0.2, 0.3]), q=np.array([1.0, 0.0, 0.0, 0.0]))
        constraint = [1, 0, 0]
        result = first.plan_path(joints, pose, constraint_pose=constraint, arms_tag="left")
        check("original_result_object_preserved", result is first.last)
        check(
            "original_args_preserved",
            first.inputs[-1][0] is joints
            and first.inputs[-1][1] is pose
            and first.inputs[-1][2] is constraint
            and first.inputs[-1][3] == "left",
        )
        result = second.plan_batch(joints, [pose, pose], arms_tag="right")
        check(
            "batch_result_object_preserved",
            result is second.last and result["position"].shape == (2, 1, 2),
        )
        lines = [json.loads(line) for line in wrapper._LOG.read_bytes().splitlines()]
        plans = [row for row in lines if row["event"] == "plan"]
        check(
            "rounded_joints_in_original_active_order",
            plans[0]["start_joints_rounded"] == [0.12346, 0.65432],
        )
        check(
            "target_values_preserved",
            plans[0]["targets"][0] == dict(p=[0.1, 0.2, 0.3], q=[1.0, 0.0, 0.0, 0.0]),
        )
        check(
            "trajectory_digest_exact",
            plans[1]["position"]["sha256"]
            == hashlib.sha256(second.last["position"].tobytes()).hexdigest(),
        )
        before = len(lines)
        try:
            first.plan_path(joints, pose, arms_tag="fixture_error")
            preserved = False
        except RuntimeError as error:
            preserved = str(error) == "original_fixture_error"
        check("original_exceptions_preserved", preserved)
        after = len(wrapper._LOG.read_bytes().splitlines())
        runner = (args.delivery / "resident_reset_experiment.py").read_bytes()
        original = args.wrapper.with_name("resident_experiment.py").read_bytes()
        transformed = original.replace(
            b'str(args.root / "measured_entry.py")', b'str(args.root / "reset_planner_entry.py")'
        )
        check(
            "runner_content_exact_single_filename_transform",
            runner.replace(b"\r\n", b"\n") == transformed.replace(b"\r\n", b"\n"),
        )
        payload = dict(
            scope="CPU_fixture_signatures_no_GPU_no_model_no_sim",
            checks=checks,
            passed=sum(row["passed"] for row in checks),
            total=len(checks),
            wrapper_sha256=hashlib.sha256(args.wrapper.read_bytes()).hexdigest(),
            note=(
                "A wrapper logs no diagnostic entry when original plan raises; "
                "exception is preserved. Runner also normalizes CRLF to LF."
            ),
            runner_raw_bytes_equal=runner == transformed,
            failed_plan_trace_recorded=after > before,
        )
        (args.out / "review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload))
    finally:
        for name, old in previous.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


if __name__ == "__main__":
    main()
