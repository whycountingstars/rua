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
    args = parser.parse_args()
    manifest = args.delivery / "manifest.json"
    plan = json.loads(manifest.read_bytes())
    for name, expected in plan["source_sha256"].items():
        if hashlib.sha256((args.root / name).read_bytes()).hexdigest() != expected:
            raise ValueError("fresh_control_source_changed:" + name)
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != plan["runner_sha256"]:
        raise ValueError("fresh_control_runner_changed")
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "plan.json", plan)
    commands, prepared = [], {}

    def run(command, label, gpu=True):
        if gpu:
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
                line.startswith(plan["uuid"]) for line in processes.splitlines()
            ):
                raise RuntimeError("fresh_control_gpu_busy")
        started = time.perf_counter()
        with (args.out / (label + ".log")).open("w") as log:
            try:
                code = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(
                label=label, command=command, returncode=code, seconds=time.perf_counter() - started
            )
        )
        save(args.out / "commands.json", commands)
        print(json.dumps(commands[-1]), flush=True)
        return code

    for skill in sorted({x["skill"] for x in plan["cases"]}):
        cases = [x for x in plan["cases"] if x["skill"] == skill]
        for arm in plan["arms"]:
            work = args.out / arm / skill
            code = run(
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
                    skill,
                    "--assets",
                    str(args.root / "assets"),
                    "--seeds",
                    *[str(x["seed"]) for x in cases],
                ],
                arm + "_" + skill + "_prepare",
                False,
            )
            prepared[(arm, skill)] = code == 0
            if code:
                continue
            for case in cases:
                source = args.root / case["source_layout"]
                if hashlib.sha256(source.read_bytes()).hexdigest() != case["layout_sha256"]:
                    raise ValueError("fresh_control_layout_changed")
                shutil.copyfile(source, work / f"campaign/splits/{case['seed']}.json")
    scheduled = []
    for case in plan["cases"]:
        for arm in case["order"]:
            skill, seed = case["skill"], case["seed"]
            row = dict(arm=arm, skill=skill, seed=seed, policy_attempted=False)
            if prepared[(arm, skill)]:
                label = f"{arm}_{skill}_{seed}"
                job = args.out / (label + ".json")
                save(
                    job,
                    dict(
                        episodes=[
                            dict(
                                work_root=str(args.out / arm / skill),
                                seed=seed,
                                device_uuid=plan["uuid"],
                                clip_path=str(args.root / "downloads/ViT-B-32.pt"),
                            )
                        ]
                    ),
                )
                code = run(
                    [
                        sys.executable,
                        str(args.root / "measured_entry.py"),
                        "--bridge",
                        str(args.root),
                        "--plan",
                        str(job),
                        "--out",
                        str(args.out / (label + "_timing")),
                    ],
                    label,
                )
                row.update(policy_attempted=True, child_returncode=code)
            scheduled.append(row)
            save(args.out / "scheduled_coverage.json", scheduled)
    save(
        args.out / "finished.json",
        dict(
            scheduled_rows=len(scheduled),
            planned_policy_episodes=12,
            diagnostic_only=True,
            does_not_retroactively_pass_candidate_strict_gate=True,
        ),
    )


if __name__ == "__main__":
    main()
