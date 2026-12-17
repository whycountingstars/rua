import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--uuid", required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    baseline = args.root / "overnight_20261212/baseline_v1"
    configuration = json.loads((baseline / "plan.json").read_bytes())
    bridge = args.root / "overnight_20261212/fast_caller_delivery/B_bridge"
    plan = dict(scope="FastRUA4B_shared_executor_adaptation", cases=[], gpu_uuid=args.uuid)
    commands = []

    def save():
        (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        (args.out / "commands.json").write_text(json.dumps(commands, indent=2), encoding="utf-8")

    def run(command, label, timeout=600):
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w", encoding="utf-8") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(
                label=label, command=command, returncode=code, seconds=time.perf_counter() - started
            )
        )
        save()
        print(json.dumps(commands[-1]), flush=True)
        return code

    for skill in configuration["tasks"]:
        source = baseline / skill
        valid = [
            seed
            for seed in configuration["seeds"]
            if (source / f"campaign/splits/{seed}.json").is_file()
        ]
        for seed in configuration["seeds"]:
            plan["cases"].append(dict(skill=skill, seed=seed, valid_layout=seed in valid))
        save()
        if not valid:
            continue
        work = args.out / skill
        command = [
            sys.executable,
            str(bridge / "compile_once_entry.py"),
            "prepare",
            "--source",
            str(args.root / "sources/B_CompileOnce"),
            "--tarball",
            str(args.root / "robotwin-official-6dde571.tar.gz"),
            "--assets",
            str(args.root / "assets"),
            "--work-root",
            str(work),
            "--skill",
            skill,
            "--seeds",
            *map(str, valid),
        ]
        if run(command, skill + "_prepare"):
            continue
        if run(
            [sys.executable, str(bridge / "stage_fast_caller.py"), "--work-root", str(work)],
            skill + "_stage",
        ):
            continue
        for seed in valid:
            name = f"{seed}.json"
            shutil.copyfile(source / "campaign/splits" / name, work / "campaign/splits" / name)

    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:19321/health", timeout=5) as response:
                health = json.load(response)
            if health.get("ready") and health.get("model") == "Haodong082399/Fast-RUA-4B-SFT":
                break
        except (OSError, ValueError):
            pass
        if (args.root / "overnight_20261212/fast_service_failed.json").is_file():
            raise RuntimeError("exact_Fast_model_service_failed_no_robot_score")
        time.sleep(10)
    plan["service_identity"] = health
    save()
    for case in plan["cases"]:
        if not case["valid_layout"]:
            continue
        work = args.out / case["skill"]
        if not (work / "campaign/candidates/S").is_dir():
            continue
        query = subprocess.run(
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
            query.returncode
            or processes.returncode
            or int(query.stdout.strip()) > 256
            or any(line.startswith(args.uuid) for line in processes.stdout.splitlines())
        ):
            raise RuntimeError("simulation_GPU_not_free_before_new_trial")
        command = [
            sys.executable,
            str(bridge / "fast_caller_entry.py"),
            "--work-root",
            str(work),
            "--checkpoint",
            str(args.root / "overnight_20261212/Fast-RUA-4B-SFT"),
            "--clip-path",
            str(args.root / "downloads/ViT-B-32.pt"),
            "--device-uuid",
            args.uuid,
            "--base-url",
            "http://127.0.0.1:19321/v1",
            "--seed",
            str(case["seed"]),
        ]
        run(command, f"{case['skill']}_{case['seed']}", 1200)
    (args.out / "finished.json").write_text(
        json.dumps(dict(complete=True, commands=len(commands))), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
