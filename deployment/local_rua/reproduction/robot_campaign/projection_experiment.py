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
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--uuid", required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    contracts = json.loads((args.root / "projection_contracts.json").read_bytes())
    config = json.loads((args.baseline / "plan.json").read_bytes())
    cases = []
    tasks = [row["skill"] for row in contracts.values()]
    for skill in tasks:
        source = args.baseline / skill
        for seed in config["seeds"]:
            path = source / f"campaign/splits/{seed}.json"
            cases.append(
                dict(
                    skill=skill,
                    seed=seed,
                    valid_layout=path.is_file(),
                    layout_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest()
                    if path.is_file()
                    else None,
                )
            )
    save(
        args.out / "plan.json",
        dict(
            cases=cases,
            treatments=["original", "projection"],
            order="alternating_original_first_by_task_plus_seed_index",
            budget="unchanged_original_90_calls_90_sim_seconds_240_wall_seconds",
            development_only=True,
            no_new_learning_or_GT_policy_input=True,
            source_hashes={
                name: hashlib.sha256((args.root / name).read_bytes()).hexdigest()
                for name in [
                    "projection_entry.py",
                    "projection_contracts.json",
                    "measured_entry.py",
                    "projection_experiment.py",
                ]
            },
        ),
    )
    records = []

    def run(command, label, needs_gpu=True):
        if needs_gpu:
            gpu = subprocess.run(
                [
                    "nvidia-smi",
                    "-i",
                    args.uuid,
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                capture_output=True,
            )
            processes = subprocess.run(
                ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"],
                text=True,
                capture_output=True,
            )
            if (
                gpu.returncode
                or processes.returncode
                or int(gpu.stdout.strip()) > 256
                or any(line.startswith(args.uuid) for line in processes.stdout.splitlines())
            ):
                raise RuntimeError("assigned_device_not_free_before_trial")
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w") as log:
            try:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=600)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
        records.append(
            dict(
                label=label, command=command, returncode=code, seconds=time.perf_counter() - started
            )
        )
        save(args.out / "commands.json", records)
        print(json.dumps(records[-1]), flush=True)
        return code

    for skill in tasks:
        seeds = [item["seed"] for item in cases if item["skill"] == skill and item["valid_layout"]]
        if not seeds:
            continue
        for treatment in ("original", "projection"):
            work = args.out / treatment / skill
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
                skill,
                "--assets",
                str(args.root / "assets"),
                "--seeds",
                *map(str, seeds),
            ]
            if run(command, f"{treatment}_{skill}_prepare", False):
                raise RuntimeError("preparation_failed")
            for seed in seeds:
                name = f"{seed}.json"
                shutil.copyfile(
                    args.baseline / skill / "campaign/splits" / name,
                    work / "campaign/splits" / name,
                )
        for seed_index, seed in enumerate(seeds):
            order = (
                ("original", "projection")
                if (tasks.index(skill) + seed_index) % 2 == 0
                else ("projection", "original")
            )
            for treatment in order:
                work = args.out / treatment / skill
                label = f"{treatment}_{skill}_{seed}"
                if treatment == "original":
                    path = args.out / (label + ".json")
                    save(
                        path,
                        dict(
                            episodes=[
                                dict(
                                    work_root=str(work),
                                    seed=seed,
                                    device_uuid=args.uuid,
                                    clip_path=str(args.root / "downloads/ViT-B-32.pt"),
                                )
                            ]
                        ),
                    )
                    command = [
                        sys.executable,
                        str(args.root / "measured_entry.py"),
                        "--bridge",
                        str(args.root),
                        "--plan",
                        str(path),
                        "--out",
                        str(args.out / (label + "_timing")),
                    ]
                else:
                    command = [
                        sys.executable,
                        str(args.root / "projection_entry.py"),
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
                        "--contracts",
                        str(args.root / "projection_contracts.json"),
                    ]
                run(command, label)
    save(args.out / "finished.json", dict(complete=True, commands=len(records)))


if __name__ == "__main__":
    main()
