import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKILL = "move_can_pot_d885e5"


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
            raise ValueError("anchor_confirmation_source_changed:" + name)
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "plan.json", plan)
    commands, coverage = [], []

    def free():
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
            or any(x.startswith(args.uuid) for x in processes.stdout.splitlines())
        ):
            raise RuntimeError("anchor_confirmation_gpu_not_free_before_trial")

    def run(command, label, needs_gpu=True):
        if needs_gpu:
            free()
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w") as handle:
            try:
                code = subprocess.run(
                    command, stdout=handle, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(
                command=command, label=label, returncode=code, seconds=time.perf_counter() - started
            )
        )
        save(args.out / "commands.json", commands)
        print(json.dumps(commands[-1]), flush=True)
        return code

    def prepare(work, label):
        return run(
            [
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
                SKILL,
                "--assets",
                str(args.root / "assets"),
                "--seeds",
                *map(str, plan["seeds"]),
            ],
            label,
            False,
        )

    reference = args.out / "reference"
    if prepare(reference, "reference_prepare"):
        raise RuntimeError("anchor_confirmation_reference_prepare_failed")
    valid = []
    for seed in plan["seeds"]:
        run(
            [
                sys.executable,
                str(args.root / "compile_once_entry.py"),
                "worker",
                "--work-root",
                str(reference),
                "--clip-path",
                str(args.root / "downloads/ViT-B-32.pt"),
                "--device-uuid",
                args.uuid,
                "--operation",
                "materialize",
                "--seed",
                str(seed),
            ],
            f"reference_{seed}_materialize",
        )
        layout = reference / f"campaign/splits/{seed}.json"
        record = dict(seed=seed, valid_layout=layout.is_file(), layout_sha256=None)
        if layout.is_file():
            valid.append(seed)
            record["layout_sha256"] = hashlib.sha256(layout.read_bytes()).hexdigest()
        coverage.append(record)
        save(args.out / "layout_coverage.json", coverage)
    prepared = {}
    for offset_name in plan["offset_names"]:
        for arm in plan["arms"]:
            work = args.out / offset_name / arm
            ok = prepare(work, offset_name + "_" + arm + "_prepare") == 0
            prepared[(offset_name, arm)] = ok
            if ok:
                for seed in valid:
                    shutil.copyfile(
                        reference / f"campaign/splits/{seed}.json",
                        work / f"campaign/splits/{seed}.json",
                    )
    executed = []
    for case in plan["cases"]:
        for arm in case["order"]:
            offset_name, seed = case["offset_name"], case["seed"]
            record = dict(seed=seed, offset_y=case["offset_y"], arm=arm)
            if seed not in valid or not prepared[(offset_name, arm)]:
                record.update(policy_attempted=False, reason="layout_or_preparation_unavailable")
            else:
                work = args.out / offset_name / arm
                code = run(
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
                        arm,
                        "--offset-y",
                        str(case["offset_y"]),
                        "--manifest",
                        str(manifest_path),
                    ],
                    f"{offset_name}_{arm}_{seed}",
                )
                record.update(policy_attempted=True, child_returncode=code)
            executed.append(record)
            save(args.out / "scheduled_coverage.json", executed)
    save(
        args.out / "finished.json",
        dict(
            complete=True,
            planned_policy_episodes=54,
            scheduled_rows=len(executed),
            source_or_threshold_tuned_after_outcomes=False,
        ),
    )


if __name__ == "__main__":
    main()
