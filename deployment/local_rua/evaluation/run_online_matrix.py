import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PIPELINE = ROOT / "deployment/local_rua/runtime/online_pipeline.py"
DEV = [("libero_10", 7, 0)]
EXTENSION = [("libero_10_swap", task, 0) for task in (3, 4, 9)]
PANELS = {"dev": DEV, "extension": EXTENSION, "all": DEV + EXTENSION}
MODES = ("staged", "reactive", "vla_only")


def build_manifest(cases, modes, settings):
    if len(modes) != 2 or len(set(modes)) != 2 or not set(modes) <= set(MODES):
        raise ValueError("Select two distinct supported modes.")
    if len(set(cases)) != len(cases):
        raise ValueError("Duplicate suite/task/seed.")
    episodes = []
    for index, (suite, task, seed) in enumerate(cases):
        order = reversed(modes) if index % 2 else modes
        for mode in order:
            episodes.append(
                dict(
                    suite=suite,
                    task=task,
                    seed=seed,
                    mode=mode,
                    directory=f"{len(episodes) + 1:03}_{suite}_t{task}_s{seed}_{mode}",
                    launch_status="scheduled",
                )
            )
    return dict(
        schema="online-matrix-v1",
        benchmark_family="LIBERO-PRO",
        modes=list(modes),
        settings=settings,
        episodes=episodes,
    )


def save_manifest(path, manifest):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def run_matrix(root, manifest):
    path = root / "manifest.json"
    settings = manifest["settings"]
    environment = os.environ.copy()
    environment.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
    for entry in manifest["episodes"]:
        directory = root / entry["directory"]
        command = [sys.executable, str(PIPELINE)]
        for key in ("mode", "suite", "task", "seed"):
            command.extend([f"--{key}", str(entry[key])])
        for key in ("max_steps", "budget_s", "vla_endpoint", "verifier_endpoint"):
            if settings.get(key) is not None:
                command.extend(["--" + key.replace("_", "-"), str(settings[key])])
        if settings["approach"]:
            command.append("--approach")
        command.extend(["--out", str(directory)])
        print(f"Starting {entry['directory']}", flush=True)
        with (root / f"{directory.name}.log").open("xb") as log:
            try:
                proc = subprocess.Popen(
                    command, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT
                )
            except OSError as exc:
                entry.update(launch_status="launch_error", launch_error=str(exc))
                save_manifest(path, manifest)
                continue
            entry["launch_status"] = "running"
            save_manifest(path, manifest)
            try:
                proc.wait(timeout=settings["budget_s"] + settings["grace_s"])
                entry["launch_status"] = "finished"
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                entry["launch_status"] = "timeout"
            except KeyboardInterrupt:
                proc.kill()
                proc.wait()
                entry.update(launch_status="interrupted", returncode=proc.returncode)
                save_manifest(path, manifest)
                raise
            entry["returncode"] = proc.returncode
            save_manifest(path, manifest)


def main():
    parser = argparse.ArgumentParser(
        description="Run alternating pairs on frozen LIBERO-PRO cases."
    )
    parser.add_argument("--panel", choices=PANELS, default="dev")
    parser.add_argument("--modes", nargs=2, choices=MODES, default=("staged", "reactive"))
    parser.add_argument("--max-steps", type=int, default=1000)
    parser.add_argument("--budget-s", type=float, default=600)
    parser.add_argument(
        "--grace-s",
        type=float,
        default=120,
        help="Additional process timeout for setup, cleanup and blocking RPCs",
    )
    parser.add_argument("--vla-endpoint", default="http://127.0.0.1:18927")
    parser.add_argument("--verifier-endpoint")
    parser.add_argument("--approach", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    if args.max_steps <= 0 or not math.isfinite(args.budget_s) or args.budget_s <= 0:
        parser.error("max-steps and budget-s must be positive and finite")
    if not math.isfinite(args.grace_s) or args.grace_s < 0:
        parser.error("grace-s must be nonnegative and finite")
    settings = {
        key: getattr(args, key)
        for key in (
            "max_steps",
            "budget_s",
            "grace_s",
            "vla_endpoint",
            "verifier_endpoint",
            "approach",
        )
    }
    try:
        manifest = build_manifest(PANELS[args.panel], args.modes, settings)
    except ValueError as exc:
        parser.error(str(exc))
    manifest["panel"] = args.panel
    root = args.out.resolve()
    root.mkdir(parents=True, exist_ok=False)
    save_manifest(root / "manifest.json", manifest)
    if not args.plan_only:
        run_matrix(root, manifest)


if __name__ == "__main__":
    main()
