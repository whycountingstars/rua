import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    jobs = [
        dict(task=0, target="alphabet_soup_1", mode="vla_only"),
        dict(task=0, target="alphabet_soup_1", mode="hybrid"),
        dict(task=3, target="bbq_sauce_1", mode="hybrid"),
        dict(task=3, target="bbq_sauce_1", mode="vla_only"),
    ]
    plan = dict(
        jobs=jobs,
        seed=0,
        suite="libero_object_swap",
        endpoint="http://127.0.0.1:18929",
        max_steps=600,
        max_vla_chunks=120,
        budget_s=300,
        control_scope=(
            "Reset/load/health excluded; perception/approach/VLA-RPC/all actions included"
        ),
        sources={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(__file__).parent.glob("*.py")
        },
        onnx_sha256="753de00d50f3b4475ac91e66b76d6aea8df9ad3236ffa7d6c12b471829394dbb",
        source_checkpoint_sha256="4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13",
        weights_transfer_running=False,
        control_inputs="RGB/depth/calibration/EEF; explicit target/task; no GT positions",
        scope=(
            "Two historical development tasks; independent processes/same seed and budgets; "
            "model sampling/network not deterministic; no generalization certification"
        ),
        quality_gate=(
            "Same initial pixels/state, no fewer native successes; "
            "only completed successes for task-speed ratio, failures still counted"
        ),
        planner_model_calls=0,
        coder4b_calls=0,
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    results = []
    env = dict(os.environ, OPENBLAS_NUM_THREADS="4", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")
    for job in jobs:
        run = args.out / f"{job['mode']}_t{job['task']}_s0"
        command = [
            sys.executable,
            str(Path(__file__).with_name("run_episode.py")),
            "--mode",
            job["mode"],
            "--task",
            str(job["task"]),
            "--seed",
            "0",
            "--target",
            job["target"],
            "--vla-endpoint",
            plan["endpoint"],
            "--onnx",
            str(ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx"),
            "--onnx-sha",
            plan["onnx_sha256"],
            "--max-steps",
            "600",
            "--max-vla-chunks",
            "120",
            "--budget-s",
            "300",
            "--out",
            str(run),
        ]
        print("EPISODE_START", run.name, flush=True)
        started = time.monotonic()
        with (args.out / (run.name + ".log")).open("w") as handle:
            try:
                process = subprocess.run(
                    command, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, timeout=440
                )
                exit_code = process.returncode
            except subprocess.TimeoutExpired:
                exit_code = "supervisor_timeout"
        result = (
            json.loads((run / "result.json").read_text())
            if (run / "result.json").exists()
            else dict(status="missing_result")
        )
        results.append(
            dict(
                job=job,
                run=str(run),
                exit_code=exit_code,
                wall_s=time.monotonic() - started,
                result=result,
            )
        )
        (args.out / "episodes.json").write_text(json.dumps(results, indent=2))
        print("EPISODE_END", run.name, json.dumps(result), flush=True)
    (args.out / "complete.json").write_text(
        json.dumps(dict(complete=True, episodes=len(results)), indent=2)
    )


if __name__ == "__main__":
    main()
