"""Serve the specified LIBERO-130 checkpoint through native RPent HTTP RPC."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")


def main():
    marker = ROOT / "logs/download_complete.json"
    if not marker.is_file():
        raise SystemExit("CHECKPOINT_NOT_VERIFIED")
    query = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    available = [
        line.split(",")[0].strip()
        for line in query.stdout.splitlines()
        if int(line.split(",")[2]) < 512 and int(line.split(",")[3]) >= 11000
    ]
    if not available:
        raise SystemExit("GPU_UNAVAILABLE")
    os.environ["CUDA_VISIBLE_DEVICES"] = available[0]
    os.environ["OMP_NUM_THREADS"] = "4"
    os.environ["OPENBLAS_NUM_THREADS"] = "4"
    os.environ["MKL_NUM_THREADS"] = "4"
    os.environ["ROBOT_PLATFORM"] = "LIBERO"
    os.environ["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"
    os.environ["OPENPI_DATA_HOME"] = "/home/wangxiaoyu/vla/cache/openpi"
    os.environ["HF_HOME"] = "/mnt/conda/wangxiaoyu/rua/cache/huggingface"
    if hasattr(os, "sched_getaffinity"):
        os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:8])
    sys.path.insert(0, str(ROOT / "RPent"))
    import numpy as np
    from rpent.robots.components.pi05_vla_server import Pi05VLAFacade

    started = time.monotonic()
    facade = Pi05VLAFacade(
        model_path=str(ROOT / "checkpoints/pi05_libero_130"),
        embodiment="libero",
    )
    observation = {
        "main_images": np.zeros((1, 256, 256, 3), dtype=np.uint8),
        "wrist_images": np.zeros((1, 256, 256, 3), dtype=np.uint8),
        "extra_view_images": None,
        "states": np.zeros((1, 8), dtype=np.float32),
        "task_descriptions": ["pick the alphabet soup and place it in the basket"],
    }
    actions = np.asarray(facade.predict(observation))
    if actions.ndim != 3 or actions.shape[0] != 1 or actions.shape[-1] != 7:
        raise RuntimeError(f"Unexpected model output shape: {actions.shape}")
    if not np.isfinite(actions).all():
        raise RuntimeError("Non-finite action output")
    report = {
        "checkpoint": json.loads(marker.read_text())["repo"],
        "revision": json.loads(marker.read_text())["revision"],
        "host": socket.gethostname(),
        "cuda_visible_devices": available[0],
        "shape": list(actions.shape),
        "finite": True,
        "startup_seconds": time.monotonic() - started,
        "scope": "synthetic observation inference; does not establish task success",
    }
    (ROOT / "logs/inference_smoke.json").write_text(json.dumps(report, indent=2))
    print("RUA_VLA_READY", json.dumps(report), flush=True)
    facade.serve(transport="http", host="127.0.0.1", port=18105)


if __name__ == "__main__":
    main()
