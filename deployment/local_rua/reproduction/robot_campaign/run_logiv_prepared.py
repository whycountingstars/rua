import json
import os
import subprocess
import time
from pathlib import Path


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212")
    tools = json.loads((root / "logiv_tools_v1/entrypoints.json").read_bytes())
    if not (tools.get("built") and tools.get("smoke_tested")):
        raise ValueError("LOGIV_original_planner_tools_not_ready")
    path = root / "logiv_v1/execution.json"
    receipt = json.loads(path.read_bytes())
    for index, command in enumerate(receipt["commands"]):
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "-i",
                os.environ["CUDA_VISIBLE_DEVICES"],
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
        )
        if gpu.returncode or int(gpu.stdout.strip()) > 256:
            raise RuntimeError("assigned_device_unavailable_or_occupied")
        started = time.monotonic()
        with (root / f"logiv_v1/actual_episode_{index:03d}.log").open("w") as log:
            try:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=600)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
        receipt["executions"].append(
            dict(command=command, returncode=code, seconds=time.monotonic() - started)
        )
        path.write_text(json.dumps(receipt, indent=2))
        print(json.dumps(receipt["executions"][-1]), flush=True)
    receipt["executed"] = True
    path.write_text(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
