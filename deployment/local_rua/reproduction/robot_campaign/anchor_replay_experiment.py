import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.delivery / "manifest.json").read_bytes())
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_replay_source_changed")
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    started = time.monotonic()
    prerequisite = args.root / "overnight_20261212/fresh_control_v1/finished.json"
    while not prerequisite.is_file():
        if time.monotonic() - started > 7200:
            raise TimeoutError("bounded_anchor_replay_wait")
        time.sleep(10)
    records = []
    os.environ["CUDA_VISIBLE_DEVICES"] = plan["uuid"]
    for case in plan["cases"]:
        memory = subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                plan["uuid"],
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            text=True,
        )
        processes = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"],
            text=True,
        )
        if int(memory.strip()) > 256 or any(
            x.startswith(plan["uuid"]) for x in processes.splitlines()
        ):
            raise RuntimeError("anchor_replay_assigned_gpu_busy")
        work = args.root / "overnight_20261212/anchor_confirmation_v1/plus60" / case["arm"]
        episode = f"F__fallback__reproduction__{case['seed']}__a1"
        label = f"plus60_{case['arm']}_{case['seed']}"
        command = [
            sys.executable,
            str(args.delivery / "record_anchor_replay.py"),
            "--work-root",
            str(work),
            "--episode-id",
            episode,
            "--apparatus",
            str(work / "campaign/evidence" / episode / "apparatus_evaluation_only.json"),
            "--bridge",
            str(args.delivery),
            "--out",
            str(args.out / label),
        ]
        before = time.monotonic()
        with (args.out / (label + ".log")).open("w") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=900
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        records.append(
            dict(case=case, command=command, returncode=code, seconds=time.monotonic() - before)
        )
        (args.out / "commands.json").write_text(json.dumps(records, indent=2))
        print(json.dumps(records[-1]), flush=True)
    (args.out / "finished.json").write_text(
        json.dumps(
            dict(
                replay_only=True,
                policy_episodes=0,
                attempted=len(records),
                finished_marker_not_native_score=True,
            )
        )
    )


if __name__ == "__main__":
    main()
