import argparse
import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deploy", type=Path)
    args = parser.parse_args()
    source = Path(__file__).parent
    project = source.parents[3]
    if args.deploy is None:
        delivery = project / "runs/A_robot_campaign_20261212_v1/head_capture_delivery_v1"
        delivery.mkdir(exist_ok=False)
        runner = (source / "projection_experiment.py").read_text(encoding="utf-8")
        transforms = {
            "projection_entry.py": "head_capture_entry.py",
            "projection_contracts.json": "head_capture_tasks.json",
            "projection_experiment.py": "head_capture_experiment.py",
            '"projection"': '"head_capture"',
        }
        for old, new in transforms.items():
            if old not in runner:
                raise ValueError("head_runner_transform_missing:" + old)
            runner = runner.replace(old, new)
        (delivery / "head_capture_experiment.py").write_text(runner, encoding="utf-8", newline="\n")
        (delivery / "head_capture_entry.py").write_bytes(
            (source / "head_capture_entry.py").read_bytes()
        )
        (delivery / "head_capture_tasks.json").write_text(
            json.dumps({"can": {"skill": "move_can_pot_d885e5"}}), encoding="utf-8"
        )
        names = [p.name for p in delivery.iterdir()]
        plan = dict(
            frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
            development_seeds=[110001, 110002, 110003],
            parent_runner_sha256=hashlib.sha256(
                (source / "projection_experiment.py").read_bytes()
            ).hexdigest(),
            transforms=transforms,
            original_head_pixels_actions_budgets_required=True,
            original_update_render_and_lighting_and_wrist_pose_updates_unchanged=True,
            no_projection_resident_or_RGBA_reuse=True,
            no_cross_capture_cache=True,
            files_sha256={
                name: hashlib.sha256((delivery / name).read_bytes()).hexdigest() for name in names
            },
        )
        (delivery / "delivery.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        print(json.dumps(dict(frozen=True, delivery=str(delivery))))
        return
    delivery = args.deploy.resolve()
    plan = json.loads((delivery / "delivery.json").read_bytes())
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("head_frozen_delivery_changed:" + name)
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" "$RC_CODE/head_capture_experiment.py" --root "$RC_CODE" \\
 --baseline "$RC_CODE/overnight_20261212/baseline_v1" \\
 --out "$RC_CODE/overnight_20261212/head_capture_development_v1" \\
 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c \\
 > "$RC_CODE/overnight_20261212/head_capture_development_v1.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/head_capture_development_v1.exit"
"""
    shell = delivery / "head_capture_development_v1.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for name in [*plan["files_sha256"], shell.name]:
                sftp.put(str(delivery / name), REMOTE_CODE + "/" + name)
        receipt = run(
            client,
            "tmux new-session -d -s rua-head-capture-v1-20261212 "
            + shlex.quote("bash " + REMOTE_CODE + "/" + shell.name),
        )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("head_capture_stage_failed")


if __name__ == "__main__":
    main()
