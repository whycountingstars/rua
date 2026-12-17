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
    original = json.loads((args.baseline / "plan.json").read_bytes())
    cases = []
    for skill in original["tasks"]:
        for seed in original["seeds"]:
            source = args.baseline / skill
            split = source / f"campaign/splits/{seed}.json"
            if not split.is_file():
                cases.append(dict(skill=skill, seed=seed, eligible=False, reason="no_valid_layout"))
                continue
            cases.append(dict(skill=skill, seed=seed, eligible=True, source=str(source)))
    save(
        args.out / "plan.json",
        dict(
            cases=cases,
            treatments=["cold_one_process_per_episode", "resident_one_process_per_task"],
            fixed_order="task0_cold_first_task1_warm_first_alternating",
            notes=[
                "All imports, source validation, scene setup, model loading and cleanup charged.",
                "Same exact layout files copied; source skills and runtime unchanged.",
                "This compares process architecture, not different robot policies.",
                "Resident fresh scene each episode, original per-seed initialization retained.",
                "All valid baseline layouts included regardless of baseline policy success.",
            ],
            runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            worker_sha256=hashlib.sha256(
                (args.root / "measured_entry.py").read_bytes()
            ).hexdigest(),
        ),
    )
    receipts = []

    def run(command, name, timeout):
        if name.endswith("_prepare") is False:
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
                or any(row.startswith(args.uuid) for row in processes.stdout.splitlines())
            ):
                save(
                    args.out / "resource_stop.json",
                    dict(gpu=gpu.stdout, processes=processes.stdout),
                )
                raise RuntimeError("assigned_device_not_free_before_new_process")
        started = time.perf_counter()
        with (args.out / (name + ".log")).open("w") as log:
            try:
                result = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout
                )
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
        record = dict(
            name=name, command=command, seconds=time.perf_counter() - started, returncode=code
        )
        receipts.append(record)
        save(args.out / "commands.json", receipts)
        print(json.dumps(record), flush=True)

    for task_index, skill in enumerate(original["tasks"]):
        eligible = [row for row in cases if row["skill"] == skill and row["eligible"]]
        if not eligible:
            continue
        for treatment in ["cold", "resident"] if task_index % 2 == 0 else ["resident", "cold"]:
            source = Path(eligible[0]["source"])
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
                *[str(row["seed"]) for row in eligible],
            ]
            run(command, f"{treatment}_{skill}_prepare", 60)
            if receipts[-1]["returncode"]:
                continue
            for row in eligible:
                split = f"{row['seed']}.json"
                shutil.copyfile(
                    source / "campaign/splits" / split, work / "campaign/splits" / split
                )
            groups = [[row] for row in eligible] if treatment == "cold" else [eligible]
            for group_index, group in enumerate(groups):
                name = f"{treatment}_{skill}_{group_index}"
                plan = args.out / (name + ".json")
                save(
                    plan,
                    dict(
                        episodes=[
                            dict(
                                work_root=str(work),
                                seed=row["seed"],
                                clip_path=str(args.root / "downloads/ViT-B-32.pt"),
                                device_uuid=args.uuid,
                            )
                            for row in group
                        ]
                    ),
                )
                run(
                    [
                        sys.executable,
                        str(args.root / "measured_entry.py"),
                        "--bridge",
                        str(args.root),
                        "--plan",
                        str(plan),
                        "--out",
                        str(args.out / (name + "_timing")),
                    ],
                    name,
                    600 * len(group),
                )
    save(args.out / "finished.json", dict(complete=True, commands=len(receipts)))


if __name__ == "__main__":
    main()
