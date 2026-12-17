import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.delivery / "manifest.json").read_bytes())
    parent = args.root / "fresh_control_delivery_v1/manifest.json"
    if sha(parent) != plan["parent_manifest_sha256"]:
        raise ValueError("fresh_resume_parent_changed")
    original = json.loads(parent.read_bytes())
    if sha(Path(__file__)) != plan["runner_sha256"]:
        raise ValueError("fresh_resume_runner_changed")
    for name, expected in original["source_sha256"].items():
        if sha(args.root / name) != expected:
            raise ValueError("fresh_resume_original_source_changed")
    work_root = args.root / "overnight_20261212/fresh_control_v1"
    prior = json.loads((work_root / "commands.json").read_bytes())
    attempted = {x["label"] for x in prior if not x["label"].endswith("_prepare")}
    if attempted != set(plan["already_attempted_labels"]):
        raise ValueError("fresh_resume_unexpected_previous_attempts")
    pending = []
    for case in original["cases"]:
        for arm in case["order"]:
            skill, seed = case["skill"], case["seed"]
            label = f"{arm}_{skill}_{seed}"
            if label in attempted:
                continue
            work = work_root / arm / skill
            if sha(work / f"campaign/splits/{seed}.json") != case["layout_sha256"]:
                raise ValueError("fresh_resume_layout_changed")
            evidence = work / f"campaign/evidence/F__fallback__reproduction__{seed}__a1"
            if evidence.exists():
                raise ValueError("fresh_resume_refuse_existing_episode:" + label)
            pending.append(dict(label=label, arm=arm, skill=skill, seed=seed, work_root=str(work)))
    if len(pending) != plan["planned_remaining_children"]:
        raise ValueError("fresh_resume_pending_count_mismatch")
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    (args.out / "preflight.json").write_text(
        json.dumps(
            dict(
                previous_commands_sha256=sha(work_root / "commands.json"),
                pending=pending,
                previous_attempts=sorted(attempted),
                policy_retries=0,
                parent_scope_not_reselected_by_outcomes=True,
            ),
            indent=2,
        )
    )
    commands = []
    for case in pending:
        memory = subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                original["uuid"],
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
            x.startswith(original["uuid"]) for x in processes.splitlines()
        ):
            raise RuntimeError("fresh_resume_device_not_free")
        label = case["label"]
        job = args.out / (label + ".json")
        job.write_text(
            json.dumps(
                dict(
                    episodes=[
                        dict(
                            work_root=case["work_root"],
                            seed=case["seed"],
                            device_uuid=original["uuid"],
                            clip_path=str(args.root / "downloads/ViT-B-32.pt"),
                        )
                    ]
                )
            )
        )
        command = [
            sys.executable,
            str(args.root / "measured_entry.py"),
            "--bridge",
            str(args.root),
            "--plan",
            str(job),
            "--out",
            str(args.out / (label + "_timing")),
        ]
        started = time.monotonic()
        with (args.out / (label + ".log")).open("w") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(label=label, command=command, returncode=code, seconds=time.monotonic() - started)
        )
        (args.out / "commands.json").write_text(json.dumps(commands, indent=2))
        print(json.dumps(commands[-1]), flush=True)
    (args.out / "finished.json").write_text(
        json.dumps(
            dict(
                policy_retries=0,
                previous_attempts=len(attempted),
                new_attempts=len(commands),
                original_planned_children=12,
                original_interruption_history_preserved=True,
            )
        )
    )


if __name__ == "__main__":
    main()
