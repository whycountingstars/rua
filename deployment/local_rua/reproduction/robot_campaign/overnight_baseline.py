import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--uuid", required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    tasks = [
        "move_can_pot_d885e5",
        "stack_bowls_two_79dfa1",
        "place_phone_stand_4161b3",
        "place_burger_fries_d3b046",
    ]
    seeds = [110001, 110002, 110003]
    bridge = args.root / "compile_once_entry.py"
    config = dict(
        tasks=tasks,
        seeds=seeds,
        scope="author_frozen_skills_new_episodes_not_five_paper_reproduction",
        uuid=args.uuid,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        plan_frozen_before_results=True,
        no_replacement_for_invalid_layouts=True,
        robot_run=False,
    )
    save(args.out / "plan.json", config)
    records = []

    def run(command, label):
        t0 = time.monotonic()
        with (args.out / (label + ".log")).open("w", encoding="utf-8") as log:
            try:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=600)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
        record = dict(label=label, command=command, returncode=code, seconds=time.monotonic() - t0)
        records.append(record)
        save(args.out / "commands.json", records)
        print(json.dumps(record), flush=True)
        return code

    for skill in tasks:
        work = args.out / skill
        prep = [
            sys.executable,
            str(bridge),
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
        if run(prep, skill + "_prepare"):
            continue
        for seed in seeds:
            gpu = subprocess.run(
                [
                    "nvidia-smi",
                    "-i",
                    args.uuid,
                    "--query-gpu=uuid,memory.used",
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
                or int(gpu.stdout.split(",")[1]) > 256
                or any(row.startswith(args.uuid) for row in processes.stdout.splitlines())
            ):
                save(
                    args.out / "resource_stop.json",
                    dict(gpu=gpu.stdout, processes=processes.stdout),
                )
                return
            common = [
                sys.executable,
                str(bridge),
                "worker",
                "--work-root",
                str(work),
                "--clip-path",
                str(args.root / "downloads/ViT-B-32.pt"),
                "--device-uuid",
                args.uuid,
                "--seed",
                str(seed),
            ]
            label = f"{skill}_{seed}"
            if run([*common, "--operation", "materialize"], label + "_materialize"):
                continue
            run([*common, "--operation", "episode"], label + "_episode")
    save(
        args.out / "runner_finished.json",
        dict(finished=True, commands=len(records), pid=os.getpid()),
    )


if __name__ == "__main__":
    main()
