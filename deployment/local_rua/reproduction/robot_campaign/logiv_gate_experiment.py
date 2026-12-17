import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
    run = root / "overnight_20261212"
    out = run / "logiv_evidence_v1"
    out.mkdir(exist_ok=False)
    plan = json.loads((root / "logiv_gate_plan.json").read_bytes())
    delivery = run / "evidence_gate_delivery"
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("candidate_delivery_changed:" + name)
    (out / "plan.json").write_text(json.dumps(plan, indent=2))
    uuid = plan["device_uuid"]
    environment = dict(os.environ)
    environment.update(
        RUA_LOCAL_RELAY="local-loopback-only",
        RUA_LOCAL_RELAY_URL="http://127.0.0.1:19312/v1",
        CUDA_VISIBLE_DEVICES=uuid,
    )
    with urlopen("http://127.0.0.1:19312/health", timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("credential_relay_not_ready")
    commands = []

    def execute(command, label, timeout=600):
        before = time.monotonic()
        with (out / (label + ".log")).open("w") as log:
            try:
                code = subprocess.run(
                    command, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=timeout
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(label=label, command=command, returncode=code, seconds=time.monotonic() - before)
        )
        (out / "commands.json").write_text(json.dumps(commands, indent=2))
        if code:
            raise RuntimeError("candidate_command_failed:" + label)

    work = out / "worker"
    source = run / "logiv_delivery/LOGIV"
    execute(
        [
            sys.executable,
            str(delivery / "compile_once_entry.py"),
            "prepare",
            "--source",
            str(root / "sources/B_CompileOnce"),
            "--tarball",
            str(root / "robotwin-official-6dde571.tar.gz"),
            "--assets",
            str(root / "assets"),
            "--work-root",
            str(work),
            "--skill",
            "move_can_pot_d885e5",
            "--seeds",
            *map(str, plan["seeds"]),
        ],
        "prepare",
    )
    for seed in plan["seeds"]:
        original = run / f"logiv_v1/worker/campaign/splits/{seed}.json"
        target = work / f"campaign/splits/{seed}.json"
        if hashlib.sha256(original.read_bytes()).hexdigest() != plan["layout_sha256"][str(seed)]:
            raise ValueError("original_layout_changed")
        shutil.copyfile(original, target)
    entry = str(delivery / "logiv_evidence_entry.py")
    execute(
        [
            sys.executable,
            entry,
            "--work-root",
            str(work),
            "--logiv-source",
            str(source),
            "--stage-only",
        ],
        "stage_candidate",
    )
    for seed in plan["seeds"]:
        memory = subprocess.check_output(
            ["nvidia-smi", "-i", uuid, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        )
        processes = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True
        )
        if int(memory.strip()) > 256 or any(x.startswith(uuid) for x in processes.splitlines()):
            raise RuntimeError("candidate_GPU_not_free")
        execute(
            [
                sys.executable,
                entry,
                "--work-root",
                str(work),
                "--logiv-source",
                str(source),
                "--clip-path",
                str(root / "downloads/ViT-B-32.pt"),
                "--device-uuid",
                uuid,
                "--seed",
                str(seed),
                "--downward",
                str(run / "logiv_tools_v1/FastDownward/fast-downward.py"),
                "--val",
                str(run / "logiv_tools_v1/VAL_build/bin/Validate"),
                "--model",
                "gpt-4o",
                "--key-env",
                "RUA_LOCAL_RELAY",
                "--base-url-env",
                "RUA_LOCAL_RELAY_URL",
            ],
            "candidate_" + str(seed),
        )
    (out / "finished.json").write_text(json.dumps(dict(runner_finished=True)))


if __name__ == "__main__":
    main()
