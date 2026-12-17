import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    delivery = project / "runs/B_evidence_version_gate_delivery_20261212_v1"
    plan = json.loads((delivery / "delivery.json").read_bytes())
    files = [delivery / name for name in plan["files_sha256"]]
    for path in files:
        if hashlib.sha256(path.read_bytes()).hexdigest() != plan["files_sha256"][path.name]:
            raise ValueError("B_delivery_mismatch:" + path.name)
    prior = project / "runs/rc1212/s120359m/overnight_20261212/logiv_v1/worker/campaign/splits"
    plan.update(
        scope="LOGIV_matched_adapter_evidence_version_gate_development_only",
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        seeds=[100001, 100003],
        layout_sha256={
            str(seed): hashlib.sha256((prior / f"{seed}.json").read_bytes()).hexdigest()
            for seed in [100001, 100003]
        },
        device_uuid="GPU-4adf067f-bd30-4574-7589-70f416641e1c",
        original_score="0/2_native_success_before_candidate_design",
        hypothesis="fewer_identical_unknown_visual_requests_not_success_improvement",
        no_new_layout_or_model_tuning=True,
    )
    output = project / "runs/A_robot_campaign_20261212_v1/logiv_gate_delivery_v1"
    output.mkdir(exist_ok=False)
    path = output / "logiv_gate_plan.json"
    path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    experiment = Path(__file__).with_name("logiv_gate_experiment.py")
    (output / experiment.name).write_bytes(experiment.read_bytes())
    script = f"""set -euo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT="$RC_CODE/overnight_20261212"
while [ ! -f "$RC_OUT/observe_profile_v2/phases/observe_phases.jsonl" ]; do sleep 10; done
RC_PROFILE_PROCESS="^$RC_ENV/env/bin/python $RC_CODE/profile_observe_phases.py"
while pgrep -f "$RC_PROFILE_PROCESS" >/dev/null; do sleep 5; done
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" "$RC_CODE/logiv_gate_experiment.py" > "$RC_OUT/logiv_evidence_v1.log" 2>&1
"""
    shell = output / "run_logiv_gate_v1.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        receipt = run(
            client,
            "mkdir -p " + shlex.quote(REMOTE_CODE + "/overnight_20261212/evidence_gate_delivery"),
        )
        if receipt["returncode"]:
            raise RuntimeError(receipt)
        with client.open_sftp() as sftp:
            for item in files:
                sftp.put(
                    str(item),
                    REMOTE_CODE + "/overnight_20261212/evidence_gate_delivery/" + item.name,
                )
            for item in [experiment, path, shell]:
                sftp.put(str(item), REMOTE_CODE + "/" + item.name)
        receipt = run(
            client,
            "tmux new-session -d -s rua-logiv-gate-20261212 "
            + shlex.quote("bash " + REMOTE_CODE + "/" + shell.name),
        )
    (output / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("candidate_queue_failed")


if __name__ == "__main__":
    main()
