set -eu
for probe_python in /mnt/conda/wangxiaoyu/rua/env/bin/python /mnt/conda/wangxiaoyu/vla/openpi-env/bin/python /mnt/conda/wangxiaoyu/rua/robot_campaign_20261211/env/bin/python; do
    if [ ! -x "$probe_python" ]; then
        continue
    fi
    CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 "$probe_python" - <<'PY'
import importlib.metadata as metadata
import json
import socket
import sys
from datetime import datetime, timezone

packages = {}
for distribution in metadata.distributions():
    name = distribution.metadata.get("Name", "")
    normalized = name.lower().replace("_", "-")
    if normalized.startswith("nvidia-") or normalized in {
        "torch", "torchvision", "triton", "sympy", "jinja2", "fsspec", "filelock"
    }:
        packages[normalized] = {
            "version": distribution.version,
            "root": str(distribution.locate_file("")),
            "requires_dist": distribution.requires or [],
        }
print(json.dumps({
    "python": sys.executable,
    "python_version": sys.version,
    "host": socket.gethostname(),
    "utc": datetime.now(timezone.utc).isoformat(),
    "packages": packages,
    "torch_imported": "torch" in sys.modules,
    "GPU_visibility": "disabled_for_this_metadata_probe",
}))
PY
done
