import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212")
    out = root / "logiv_retry_v2"
    out.mkdir(exist_ok=False)
    original = json.loads((root / "logiv_v1/execution.json").read_bytes())
    environment = dict(os.environ)
    environment.update(
        RUA_LOCAL_RELAY="local-loopback-only",
        RUA_LOCAL_RELAY_URL="http://127.0.0.1:19312/v1",
    )
    started = time.monotonic()
    while True:
        try:
            with urlopen("http://127.0.0.1:19312/health", timeout=5) as response:
                if response.status != 200:
                    raise RuntimeError("relay_not_ready")
            break
        except Exception as exc:
            (out / "relay_wait.json").write_text(
                json.dumps(
                    dict(elapsed_seconds=time.monotonic() - started, error_type=type(exc).__name__)
                ),
                encoding="utf-8",
            )
            if time.monotonic() - started > 1800:
                raise TimeoutError("local_credential_relay_not_available") from exc
            time.sleep(10)
    receipt = dict(
        scope="LOGIV_reconstructed_core_shared_executor_adaptation",
        original_failed_setup_preserved=True,
        relay_wait_seconds=time.monotonic() - started,
        device_uuid=environment["CUDA_VISIBLE_DEVICES"],
        executions=[],
    )
    for index, command in enumerate(original["commands"]):
        uuid = environment["CUDA_VISIBLE_DEVICES"]
        memory = subprocess.check_output(
            ["nvidia-smi", "-i", uuid, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        )
        processes = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True
        )
        if int(memory.strip()) > 256 or any(row.startswith(uuid) for row in processes.splitlines()):
            raise RuntimeError("assigned_LOGIV_retry_GPU_not_free")
        trial_started = time.monotonic()
        with (out / f"episode_{index:03d}.log").open("w", encoding="utf-8") as log:
            try:
                code = subprocess.run(
                    command, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=600
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        receipt["executions"].append(
            dict(
                index=index,
                command=command,
                returncode=code,
                seconds=time.monotonic() - trial_started,
            )
        )
        receipt["total_seconds"] = time.monotonic() - started
        (out / "execution.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        print(json.dumps(receipt["executions"][-1]), flush=True)
    receipt["finished"] = True
    (out / "execution.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
