import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
    run = root / "overnight_20261212"
    out = run / "fast_original_policy_v1"
    out.mkdir(exist_ok=False)
    plan = json.loads((root / "fast_original_policy_plan.json").read_bytes())
    for name, expected in plan["implementation_sha256"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError("original_policy_launcher_changed:" + name)
    harness = run / "fast_official_source/harness"
    source = harness / "src"
    for name, expected in plan["official_files_sha256"].items():
        if hashlib.sha256((harness / name).read_bytes()).hexdigest() != expected:
            raise ValueError("official_harness_changed:" + name)
    started = time.monotonic()
    while True:
        probe = run / "fast_original_sim_probe_v4/review.json"
        shared = run / "fast_shared_v1/finished.json"
        if (run / "fast_service_failed.json").is_file():
            raise RuntimeError("exact_model_service_failed_no_policy_score")
        if probe.is_file() and json.loads(probe.read_bytes())["status"] != "passed":
            raise RuntimeError("original_sim_preflight_failed_no_policy_score")
        if probe.is_file() and shared.is_file():
            try:
                with urlopen("http://127.0.0.1:19321/health", timeout=5) as response:
                    health = json.load(response)
                if (
                    health["ready"]
                    and health["model"] == plan["model"]
                    and health["weight_sha256"] == plan["weight_sha256"]
                ):
                    break
            except (OSError, ValueError, KeyError):
                pass
        if time.monotonic() - started > 8 * 3600:
            raise TimeoutError("bounded_original_policy_prerequisite_wait")
        time.sleep(10)
    plan.update(service_identity=health, prerequisite_wait_seconds=time.monotonic() - started)
    (out / "plan.json").write_text(json.dumps(plan, indent=2))
    wrapper = root / "fast_libero_python.sh"
    wrapper.chmod(0o700)
    environment = dict(os.environ)
    environment.update(
        PYTHONPATH=str(source),
        OPENAI_API_KEY="local-loopback-only",
        OMP_NUM_THREADS="2",
        OPENBLAS_NUM_THREADS="2",
        PYTHONUNBUFFERED="1",
    )
    commands = []
    for case in plan["cases"]:
        uuid = plan["device_uuid"]
        memory = (
            subprocess.check_output(
                [
                    "nvidia-smi",
                    "-i",
                    uuid,
                    "--query-gpu=index,memory.used",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
            )
            .strip()
            .split(",")
        )
        processes = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True
        )
        if (
            len(memory) != 2
            or int(memory[1]) > 256
            or any(line.startswith(uuid) for line in processes.splitlines())
        ):
            raise RuntimeError("original_policy_sim_GPU_not_free")
        command = [
            sys.executable,
            "-u",
            "-m",
            "rua_harness.benches.run",
            "--bench",
            "libero",
            "--task",
            case["task"],
            "--seed",
            str(case["seed"]),
            "--profile",
            "libero",
            "--python",
            str(wrapper),
            "--egl",
            memory[0].strip(),
            "--out",
            str(out / "episodes"),
        ]
        for key, value in plan["settings"].items():
            command.extend(["--set", f"{key}={value}"])
        before = time.monotonic()
        label = case["task"] + "_" + str(case["seed"])
        with (out / (label + ".log")).open("w") as log:
            try:
                code = subprocess.run(
                    command,
                    env=environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=7500,
                    cwd=str(harness),
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append(
            dict(
                case=case,
                command=command,
                returncode=code,
                complete_process_seconds=time.monotonic() - before,
            )
        )
        (out / "commands.json").write_text(json.dumps(commands, indent=2))
        print(json.dumps(commands[-1]), flush=True)
    (out / "finished.json").write_text(
        json.dumps(dict(runner_finished=True, commands=len(commands)))
    )


if __name__ == "__main__":
    main()
