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
    project = Path(__file__).resolve().parents[4]
    source = Path(__file__).parent
    if args.deploy is None:
        delivery = project / "runs/A_robot_campaign_20261212_v1/anchor_sensor_delivery_v1"
        delivery.mkdir(exist_ok=False)
        names = [
            "anchor_rebinding_entry.py",
            "anchor_rebinding_policy.py",
            "anchor_rebinding_apparatus.py",
            "anchor_sensor_experiment.py",
        ]
        for name in names:
            (delivery / name).write_bytes((source / name).read_bytes())
        snapshot = project / "runs/rc1212/s124315m/overnight_20261212/baseline_v1"
        plan = dict(
            frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
            phase="development_sensor_observability_only_no_policy_score",
            seeds=[110001, 110002],
            offsets_y=[0.0, -0.06, 0.06],
            planned_probes=6,
            apparatus_settle_seconds=0.2,
            policy_input="original_pre_post_RGBD_components_and_original_locate_result_only",
            policy_change="target_y_only_from_sensor_delta_preserve_target_x",
            no_perception_training_or_crop_change=True,
            no_projection_capture_reuse_or_resident=True,
            original_budget="90primitives_90simseconds_240wallseconds_unchanged",
            unknown_never_promoted=True,
            future_confirmation_requires_all_six_observable=True,
            observability_gate=dict(
                sensor_status="measured_in_all_six",
                displacement_y_error_max_m=0.015,
                displacement_x_error_max_m=0.015,
                displacement_z_error_max_m=0.015,
                apparatus_actual_y_error_max_m=0.003,
                apparatus_can_translation_max_m=0.003,
                apparatus_pot_rotation_max_degrees=1.0,
            ),
            layout_sha256={
                str(seed): hashlib.sha256(
                    (snapshot / f"move_can_pot_d885e5/campaign/splits/{seed}.json").read_bytes()
                ).hexdigest()
                for seed in [110001, 110002]
            },
            files_sha256={
                name: hashlib.sha256((delivery / name).read_bytes()).hexdigest() for name in names
            },
            bridge_sha256={
                "measured_entry.py": hashlib.sha256(
                    (source / "measured_entry.py").read_bytes()
                ).hexdigest(),
                "compile_once_entry.py": hashlib.sha256(
                    (
                        project / "deployment/reproduction_b/robot_campaign/compile_once_entry.py"
                    ).read_bytes()
                ).hexdigest(),
            },
        )
        (delivery / "manifest.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        print(json.dumps(dict(frozen=True, delivery=str(delivery))))
        return
    delivery = args.deploy.resolve()
    plan = json.loads((delivery / "manifest.json").read_bytes())
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_frozen_delivery_changed:" + name)
    remote_delivery = REMOTE_CODE + "/anchor_sensor_delivery_v1"
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
while [ ! -f "$RC_CODE/overnight_20261212/selective_confirmation_v1/finished.json" ]; do
 sleep 15
done
"$RC_ENV/env/bin/python" {shlex.quote(remote_delivery + "/anchor_sensor_experiment.py")} \\
 --root "$RC_CODE" --delivery {shlex.quote(remote_delivery)} \\
 --out "$RC_CODE/overnight_20261212/anchor_sensor_probe_v1" \\
 --uuid GPU-f500bc79-b91d-2603-82e4-6ff7068fa9cf \\
 > "$RC_CODE/overnight_20261212/anchor_sensor_probe_v1.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/anchor_sensor_probe_v1.exit"
"""
    shell = delivery / "anchor_sensor_probe_v1.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        receipt = run(client, "mkdir -p -- " + shlex.quote(remote_delivery))
        if receipt["returncode"]:
            raise RuntimeError(receipt)
        with client.open_sftp() as sftp:
            for name in [*plan["files_sha256"], "manifest.json", shell.name]:
                sftp.put(str(delivery / name), remote_delivery + "/" + name)
        receipt = run(
            client,
            "tmux new-session -d -s rua-anchor-sensor-v1-20261212 "
            + shlex.quote("bash " + remote_delivery + "/" + shell.name),
        )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("anchor_stage_failed")


if __name__ == "__main__":
    main()
