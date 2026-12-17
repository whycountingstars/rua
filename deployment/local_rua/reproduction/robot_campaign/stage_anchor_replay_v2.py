import argparse
import hashlib
import json
import shlex
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    args = parser.parse_args()
    delivery = args.delivery.resolve()
    plan = json.loads((delivery / "manifest.json").read_bytes())
    runner = delivery / "anchor_replay_experiment.py"
    if hashlib.sha256(runner.read_bytes()).hexdigest() != plan["runner_sha256"]:
        raise ValueError("anchor_replay_frozen_runner_changed")
    remote = REMOTE_CODE + "/anchor_replay_delivery_v2"
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" {shlex.quote(remote + "/anchor_replay_experiment.py")} \\
 --root "$RC_CODE" --delivery {shlex.quote(remote)} \\
 --out "$RC_CODE/overnight_20261212/anchor_replay_v2" \\
 > "$RC_CODE/overnight_20261212/anchor_replay_v2.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/anchor_replay_v2.exit"
"""
    shell = delivery / "anchor_replay_v2.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        receipt = run(client, "mkdir -p -- " + shlex.quote(remote))
        if receipt["returncode"]:
            raise RuntimeError(receipt)
        with client.open_sftp() as sftp:
            for name in [*plan["files_sha256"], "manifest.json", shell.name]:
                sftp.put(str(delivery / name), remote + "/" + name)
        receipt = run(
            client,
            "tmux new-session -d -s rua-anchor-replay-v2-20261212 "
            + shlex.quote("bash " + remote + "/" + shell.name),
        )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("anchor_replay_stage_failed")


if __name__ == "__main__":
    main()
