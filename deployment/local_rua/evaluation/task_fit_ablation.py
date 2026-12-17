import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"


def main():
    plan = {
        "schema": "task-fit-control-ablation-v1",
        "suite": "libero_90",
        "task": 76,
        "seed": 0,
        "routes": ["direct", "center", "part"],
        "budget": {"max_steps": 300, "budget_s": 300},
        "checkpoint": "retained m960 + clean256, unchanged VLA130",
        "noise_seed_rule": "26120900 + request index, reset for each episode",
        "hypothesis": "Does predicted part vs whole-object preapproach help VLA? May hurt.",
        "task_selection": "One detected mug in preflight; part is visible; no success screened",
        "limitations": [
            "One initial layout; task does not require handle grasp",
            "Not an end-to-end fine-grasp proof",
            "No language planner comparison",
            "Official success does not imply release and settling",
            "Identity from unique detector candidate; colors not certified",
        ],
    }
    (OUT / "control_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    deadline = time.monotonic() + 360
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while True:
        request = urllib.request.Request(
            "http://127.0.0.1:18976/call",
            json.dumps(
                {"method": "healthz", "args": [], "kwargs": {}, "session_id": None}
            ).encode(),
            {"Content-Type": "application/json"},
        )
        try:
            response = json.loads(opener.open(request, timeout=3).read())
            if response.get("ok"):
                break
        except Exception:
            pass
        if time.monotonic() > deadline:
            raise TimeoutError("VLA readiness deadline")
        time.sleep(3)
    env = os.environ.copy()
    env["RUA_LOCAL_ROOT"] = "D:/RUA_Local"
    for route in plan["routes"]:
        folder = OUT / "control" / route
        print("START", route, flush=True)
        with (OUT / ("control_" + route + ".log")).open("wb") as log:
            process = subprocess.Popen(
                [
                    sys.executable,
                    str(ROOT / "deployment/local_rua/runtime/task_fit_episode.py"),
                    "--route",
                    route,
                    "--out",
                    str(folder),
                ],
                env=env,
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                process.wait(timeout=400)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                (OUT / ("control_" + route + "_timeout.json")).write_text(
                    json.dumps({"pid": process.pid})
                )
        print("FINISHED", route, process.returncode, flush=True)


if __name__ == "__main__":
    main()
