import functools
import hashlib
import inspect
import json
import sys
from pathlib import Path

import measured_entry

_LOG = None
_PLANNERS = 0
EXPECTED = "f1012345542483f4cfbac64880a266b7ee0d4a64362d5ec6fd6985ed9c34b564"


def record(value):
    with _LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value) + "\n")


def install_reset():
    official = measured_entry._WORK / "campaign/official"
    source = official / "envs/robot/planner.py"
    if hashlib.sha256(source.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("planner_reset_requires_exact_original_source")
    sys.path.insert(0, str(official))
    from envs.robot.planner import CuroboPlanner

    if getattr(CuroboPlanner, "_rua_reset_after_warmup", False):
        return
    original = CuroboPlanner.__init__

    @functools.wraps(original)
    def initialize(self, *args, **kwargs):
        global _PLANNERS
        original(self, *args, **kwargs)
        for name in ("motion_gen", "motion_gen_batch"):
            getattr(self, name).reset(reset_seed=True)
        self._rua_planner_index = _PLANNERS
        _PLANNERS += 1
        record(dict(event="reset_after_original_warmup", planner=self._rua_planner_index))

    CuroboPlanner.__init__ = initialize
    for method_name in ("plan_path", "plan_batch"):
        method = getattr(CuroboPlanner, method_name)

        def wrap(method=method, method_name=method_name):
            signature = inspect.signature(method)

            @functools.wraps(method)
            def invoke(self, *args, **kwargs):
                import numpy as np

                bound = signature.bind(self, *args, **kwargs).arguments
                joints = bound["curr_joint_pos"]
                indices = [
                    self.all_joints.index(name)
                    for name in self.active_joints_name
                    if name in self.all_joints
                ]
                targets = bound.get("target_gripper_pose_list")
                if targets is None:
                    targets = [bound["target_gripper_pose"]]
                data = dict(
                    event="plan",
                    method=method_name,
                    planner=self._rua_planner_index,
                    start_joints_rounded=[round(float(joints[index]), 5) for index in indices],
                    targets=[dict(p=pose.p.tolist(), q=pose.q.tolist()) for pose in targets],
                    arm=bound.get("arms_tag"),
                )
                result = method(self, *args, **kwargs)
                for key in ("position", "velocity"):
                    if key in result:
                        array = np.ascontiguousarray(result[key])
                        data[key] = dict(
                            shape=list(array.shape),
                            dtype=str(array.dtype),
                            sha256=hashlib.sha256(array.tobytes()).hexdigest(),
                        )
                data["status"] = str(result.get("status"))
                record(data)
                return result

            return invoke

        setattr(CuroboPlanner, method_name, wrap())
    CuroboPlanner._rua_reset_after_warmup = True


def main():
    original_timers = measured_entry.install_timers
    original_execute = measured_entry.execute

    def hook():
        original_timers()
        install_reset()

    def execute(item, bridge):
        global _LOG, _PLANNERS
        _LOG = Path(item["work_root"]) / f"planner_reset_trace_{item['seed']}.jsonl"
        _PLANNERS = 0
        return original_execute(item, bridge)

    measured_entry.install_timers = hook
    measured_entry.execute = execute
    measured_entry.main()


if __name__ == "__main__":
    main()
