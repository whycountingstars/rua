import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--uuid", required=True)
    args = parser.parse_args()
    manifest_path = args.delivery / "manifest.json"
    plan = json.loads(manifest_path.read_bytes())
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_runner_source_changed:" + name)
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "plan.json", plan)
    records = []

    def run(command, label):
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w") as handle:
            try:
                code = subprocess.run(
                    command, stdout=handle, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        record = dict(
            command=command, label=label, returncode=code, seconds=time.perf_counter() - started
        )
        records.append(record)
        save(args.out / "commands.json", records)
        print(json.dumps(record), flush=True)
        return code

    def require_free():
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            gpu = subprocess.run(
                [
                    "nvidia-smi",
                    "-i",
                    args.uuid,
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
            )
            processes = subprocess.run(
                ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"],
                capture_output=True,
                text=True,
            )
            if (
                gpu.returncode == 0
                and processes.returncode == 0
                and int(gpu.stdout.strip()) <= 256
                and not any(x.startswith(args.uuid) for x in processes.stdout.splitlines())
            ):
                save(
                    args.out / "gpu_before_latest.json",
                    dict(uuid=args.uuid, gpu=gpu.stdout, processes=processes.stdout),
                )
                return
            time.sleep(15)
        raise RuntimeError("assigned_gpu_not_free_within_1800_seconds")

    for offset in plan["offsets_y"]:
        offset_name = {-0.06: "minus60", 0.0: "zero", 0.06: "plus60"}[offset]
        work = args.out / offset_name
        command = [
            sys.executable,
            str(args.root / "compile_once_entry.py"),
            "prepare",
            "--source",
            str(args.root / "sources/B_CompileOnce"),
            "--tarball",
            str(args.root / "robotwin-official-6dde571.tar.gz"),
            "--work-root",
            str(work),
            "--skill",
            "move_can_pot_d885e5",
            "--assets",
            str(args.root / "assets"),
            "--seeds",
            *map(str, plan["seeds"]),
        ]
        if run(command, offset_name + "_prepare"):
            raise RuntimeError("anchor_prepare_failed")
        for seed in plan["seeds"]:
            source = (
                args.root
                / "overnight_20261212/baseline_v1/move_can_pot_d885e5/campaign/splits"
                / f"{seed}.json"
            )
            if hashlib.sha256(source.read_bytes()).hexdigest() != plan["layout_sha256"][str(seed)]:
                raise ValueError("anchor_old_layout_changed")
            shutil.copyfile(source, work / f"campaign/splits/{seed}.json")
            require_free()
            run(
                [
                    sys.executable,
                    str(args.delivery / "anchor_rebinding_entry.py"),
                    "--bridge",
                    str(args.root),
                    "--work-root",
                    str(work),
                    "--clip-path",
                    str(args.root / "downloads/ViT-B-32.pt"),
                    "--device-uuid",
                    args.uuid,
                    "--seed",
                    str(seed),
                    "--arm",
                    "sensor_probe",
                    "--offset-y",
                    str(offset),
                    "--manifest",
                    str(manifest_path),
                ],
                f"sensor_{offset_name}_{seed}",
            )
    save(args.out / "finished.json", dict(complete=True, policy_episodes=0, planned_probes=6))


if __name__ == "__main__":
    main()
