import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
    out = root / "overnight_20261212/replay_v1"
    out.mkdir(exist_ok=False)
    uuid = "GPU-4662e770-186a-a14f-9854-e8d235afccef"
    os.environ["CUDA_VISIBLE_DEVICES"] = uuid
    tasks = [
        ("move_can_pot_d885e5", 110001),
        ("stack_bowls_two_79dfa1", 110001),
        ("place_phone_stand_4161b3", 110002),
        ("place_burger_fries_d3b046", 110001),
    ]
    receipt = dict(
        scope="fixed_first_valid_layout_video_replay_not_new_policy_score",
        device_uuid=uuid,
        source_sha256=hashlib.sha256((root / "record_replay.py").read_bytes()).hexdigest(),
        tasks=tasks,
        executions=[],
    )
    (out / "plan.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    for skill, seed in tasks:
        memory = subprocess.check_output(
            ["nvidia-smi", "-i", uuid, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        )
        processes = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True
        )
        if int(memory.strip()) > 256 or any(row.startswith(uuid) for row in processes.splitlines()):
            raise RuntimeError("assigned_replay_GPU_not_free")
        command = [
            sys.executable,
            str(root / "record_replay.py"),
            "--work-root",
            str(root / "overnight_20261212/baseline_v1" / skill),
            "--episode-id",
            f"F__fallback__reproduction__{seed}__a1",
            "--out",
            str(out / skill),
        ]
        started = time.monotonic()
        with (out / (skill + ".log")).open("w", encoding="utf-8") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        receipt["executions"].append(
            dict(
                skill=skill,
                seed=seed,
                command=command,
                returncode=code,
                seconds=time.monotonic() - started,
            )
        )
        (out / "execution.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        print(json.dumps(receipt["executions"][-1]), flush=True)
    (out / "finished.json").write_text(json.dumps(dict(finished=True)), encoding="utf-8")


if __name__ == "__main__":
    main()
