import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"
CASES = [
    ("libero_90", 27, "bottle_rack"),
    ("libero_90", 76, "single_mug"),
    ("libero_90", 84, "red_mug_caddy"),
    ("libero_90", 74, "book_narrow_slot"),
    ("libero_90", 16, "stack_bowls"),
    ("libero_90", 63, "stack_then_transport"),
    ("libero_goal", 3, "open_then_insert"),
    ("libero_90", 23, "close_then_open"),
    ("libero_10", 3, "bowl_then_drawer_close"),
    ("libero_10", 9, "mug_then_microwave_close"),
    ("libero_study_table", 1, "truncated_study_1"),
    ("libero_study_table", 2, "truncated_study_2"),
]


def main():
    (OUT / "scene_plan_v2.json").write_text(
        json.dumps(
            {
                "selection_before_policy_outcomes": True,
                "seed": 0,
                "cases": CASES,
                "rules": "Capabilities and dependencies selection; preserve failures",
                "not_success_episodes": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["RUA_LOCAL_ROOT"] = "D:/RUA_Local"
    for suite, task, name in CASES:
        print("PROBE", suite, task, name, flush=True)
        with (OUT / (name + "_v2.log")).open("wb") as log:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).with_name("task_fit_scene.py")),
                    "--suite",
                    suite,
                    "--task",
                    str(task),
                    "--out",
                    str(OUT / "scenes_v2" / name),
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                proc.wait(timeout=100)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                (OUT / (name + "_timeout.json")).write_text(
                    json.dumps({"pid": proc.pid}), encoding="utf-8"
                )
        print("FINISHED", name, proc.returncode, flush=True)


if __name__ == "__main__":
    main()
