import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    source = Path(__file__).parent
    out = source.parents[3] / "runs/A_robot_campaign_20261212_v1/capture_reuse_delivery_v1"
    out.mkdir(exist_ok=False)
    runner = (source / "projection_experiment.py").read_text(encoding="utf-8")
    changes = {
        "projection_entry.py": "capture_reuse_entry.py",
        "projection_contracts.json": "capture_development_tasks.json",
        "projection_experiment.py": "capture_reuse_experiment.py",
        '"projection"': '"capture_reuse"',
    }
    for old, new in changes.items():
        if old not in runner:
            raise ValueError("runner_transform_missing:" + old)
        runner = runner.replace(old, new)
    (out / "capture_reuse_experiment.py").write_text(runner, encoding="utf-8", newline="\n")
    (out / "capture_reuse_entry.py").write_bytes((source / "capture_reuse_entry.py").read_bytes())
    (out / "capture_development_tasks.json").write_text(
        json.dumps({"can": {"skill": "move_can_pot_d885e5"}}), encoding="utf-8"
    )
    files = list(out.iterdir())
    receipt = dict(
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        scope="existing_can_development_layouts_110001_110002_110003",
        not_combined_with_projection_or_resident=True,
        transforms=changes,
        parent_runner_sha256=hashlib.sha256(
            (source / "projection_experiment.py").read_bytes()
        ).hexdigest(),
        files_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    )
    (out / "delivery.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    script = f"""set -euo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" "$RC_CODE/capture_reuse_experiment.py" --root "$RC_CODE" \\
 --baseline "$RC_CODE/overnight_20261212/baseline_v1" \\
 --out "$RC_CODE/overnight_20261212/capture_reuse_development_v1" \\
 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c
"""
    shell = out / "capture_reuse_development_v1.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for path in files + [shell]:
                sftp.put(str(path), REMOTE_CODE + "/" + path.name)
        payload = f"import hashlib,pathlib\nr=pathlib.Path({REMOTE_CODE!r})\n"
        payload += f"expected={receipt['files_sha256']!r}\n"
        payload += "for name,sha in expected.items():\n"
        payload += " if hashlib.sha256((r/name).read_bytes()).hexdigest()!=sha:"
        payload += "raise ValueError('capture_upload_changed:'+name)\n"
        verified = run(client, "python3 -", payload)
        if verified["returncode"]:
            raise RuntimeError(verified)
        staged = run(
            client,
            "tmux new-session -d -s rua-capture-reuse-20261212 "
            + shlex.quote(
                "bash "
                + REMOTE_CODE
                + "/"
                + shell.name
                + " > "
                + REMOTE_CODE
                + "/overnight_20261212/capture_reuse_development_v1.log 2>&1"
            ),
        )
    (out / "stage_receipt.json").write_text(json.dumps(staged, indent=2))
    print(json.dumps(staged))
    if staged["returncode"]:
        raise RuntimeError("capture_queue_failed")


if __name__ == "__main__":
    main()
