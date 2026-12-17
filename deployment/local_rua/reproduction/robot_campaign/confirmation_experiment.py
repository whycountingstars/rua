import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--uuid", required=True)
    parser.add_argument("--projection", action="store_true")
    parser.add_argument("--development-review", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads(args.plan.read_bytes())
    expected_sources = {
        "measured_entry.py": "resident_entry_sha256",
        "projection_entry.py": "projection_entry_sha256",
        "projection_contracts.json": "projection_contracts_sha256",
    }
    for name, key in expected_sources.items():
        if hashlib.sha256((args.root / name).read_bytes()).hexdigest() != plan[key]:
            raise ValueError("confirmation_frozen_source_mismatch:" + name)
    development = json.loads(args.development_review.read_bytes())
    gate = dict(
        review_sha256=hashlib.sha256(args.development_review.read_bytes()).hexdigest(),
        decisions={},
    )
    for skill in plan["tasks"]:
        result = development["full_process_costs"].get("resident_v1/" + skill, {})
        gate["decisions"][skill] = bool(
            result.get("complete")
            and result.get("all_movements_equal")
            and result.get("all_successful")
        )
    (args.out / "development_gate.json").write_text(json.dumps(gate, indent=2), encoding="utf-8")
    if not all(gate["decisions"].values()):
        raise ValueError("confirmation_development_gate_not_passed")
    plan.update(
        device_uuid=args.uuid,
        source_sha256={
            name: hashlib.sha256((args.root / name).read_bytes()).hexdigest()
            for name in [
                "measured_entry.py",
                "resident_experiment.py",
                "projection_entry.py",
                "projection_contracts.json",
                "projection_experiment.py",
                "confirmation_experiment.py",
            ]
        },
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    baseline = args.out / "layouts"
    baseline.mkdir()
    (baseline / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    records = []

    def run(command, label, timeout):
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w", encoding="utf-8") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        records.append(
            dict(
                label=label, command=command, returncode=code, seconds=time.perf_counter() - started
            )
        )
        (args.out / "commands.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
        print(json.dumps(records[-1]), flush=True)
        return code

    for skill in plan["tasks"]:
        work = baseline / skill
        prepare = [
            sys.executable,
            str(args.root / "compile_once_entry.py"),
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
            *map(str, plan["seeds"]),
        ]
        if run(prepare, skill + "_prepare", 90):
            continue
        for seed in plan["seeds"]:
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
                gpu.returncode
                or processes.returncode
                or int(gpu.stdout.strip()) > 256
                or any(line.startswith(args.uuid) for line in processes.stdout.splitlines())
            ):
                raise RuntimeError("confirmation_GPU_not_free_before_new_process")
            command = [
                sys.executable,
                str(args.root / "compile_once_entry.py"),
                "worker",
                "--work-root",
                str(work),
                "--clip-path",
                str(args.root / "downloads/ViT-B-32.pt"),
                "--device-uuid",
                args.uuid,
                "--seed",
                str(seed),
                "--operation",
                "materialize",
            ]
            run(command, f"{skill}_{seed}_materialize", 600)
    for filename, directory in [("resident_experiment.py", "resident")]:
        run(
            [
                sys.executable,
                str(args.root / filename),
                "--root",
                str(args.root),
                "--baseline",
                str(baseline),
                "--out",
                str(args.out / directory),
                "--uuid",
                args.uuid,
            ],
            directory,
            3 * 3600,
        )
    if args.projection:
        run(
            [
                sys.executable,
                str(args.root / "projection_experiment.py"),
                "--root",
                str(args.root),
                "--baseline",
                str(baseline),
                "--out",
                str(args.out / "projection"),
                "--uuid",
                args.uuid,
            ],
            "projection",
            3 * 3600,
        )
    (args.out / "finished.json").write_text(
        json.dumps(dict(complete=True, commands=len(records))), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
