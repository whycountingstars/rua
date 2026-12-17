import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_current_vision_sim_20261209_v1"
CASES = [
    dict(
        name="bottle_vla_only",
        mode="vla_only",
        suite="libero_goal",
        task=2,
        max_steps=500,
        budget_s=420,
    ),
    dict(name="mugs_staged", mode="staged", suite="libero_10", task=4, max_steps=500, budget_s=420),
    dict(
        name="mugs_observe", mode="observe", suite="libero_10", task=4, max_steps=800, budget_s=720
    ),
]


def main():
    plan = {
        "schema": "current-vision-demo-v1",
        "seed": 0,
        "vla_endpoint": "http://127.0.0.1:18973",
        "not_formal_benchmark": True,
        "wait_for": "bottle_assisted_v2/result.json",
        "cases": CASES,
        "controls": "No simulator object state used by policy; native success terminal only",
        "selection": "Two task demonstration, no statistical success-rate claim",
        "mugs_observe": "VLA full instruction; current recognition logged, no stage acceptance",
    }
    (OUT / "matrix_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    deadline = time.monotonic() + 500
    while not (OUT / plan["wait_for"]).exists():
        if time.monotonic() > deadline:
            raise TimeoutError("First episode has not finished")
        time.sleep(1)
    environment = os.environ.copy()
    environment["RUA_LOCAL_ROOT"] = "D:/RUA_Local"
    for row in CASES:
        args = [sys.executable, str(Path(__file__).with_name("current_vision_episode.py"))]
        for key in ["mode", "suite", "task", "max_steps", "budget_s"]:
            args.extend(["--" + key.replace("_", "-"), str(row[key])])
        args.extend(
            ["--vla-endpoint", plan["vla_endpoint"], "--seed", "0", "--out", str(OUT / row["name"])]
        )
        if row["mode"] == "staged":
            args.append("--approach")
        print("STARTING", row["name"], flush=True)
        with (OUT / (row["name"] + ".log")).open("wb") as log:
            process = subprocess.Popen(
                args, env=environment, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT
            )
            try:
                process.wait(timeout=row["budget_s"] + 100)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                (OUT / (row["name"] + "_timeout.json")).write_text(
                    json.dumps({"killed_pid": process.pid})
                )
        print("FINISHED", row["name"], process.returncode, flush=True)


if __name__ == "__main__":
    main()
