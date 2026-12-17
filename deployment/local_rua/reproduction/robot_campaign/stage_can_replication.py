import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    previous = project / "runs/A_robot_campaign_20261212_v1/can_projection_confirmation_delivery_v1"
    delivery = project / "runs/A_robot_campaign_20261212_v1/can_projection_replication_delivery_v2"
    delivery.mkdir(exist_ok=False)
    original_plan = previous / "can_projection_confirmation_plan.json"
    plan = json.loads(original_plan.read_bytes())
    plan.update(
        scope="additional_twenty_unseen_layouts_same_frozen_can_projection",
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        seeds=list(range(150001, 150021)),
        prior_six_case_confirmation_seen_before_extension=True,
        no_source_skill_threshold_or_reset_change=True,
        previous_plan_sha256=hashlib.sha256(original_plan.read_bytes()).hexdigest(),
        candidate="exact_same_projection_entry_and_contracts_as_first_confirmation",
        timing_scope="simultaneous_other_device_jobs_reported_no_isolated_hardware_claim",
    )
    path = delivery / "can_projection_replication_plan_v2.json"
    path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" "$RC_CODE/can_projection_confirmation.py" \\
 --root "$RC_CODE" --plan "$RC_CODE/can_projection_replication_plan_v2.json" \\
 --development-review "$RC_CODE/projection_development_review_112729.json" \\
 --out "$RC_CODE/overnight_20261212/can_projection_replication_v2" --projection \\
 --uuid GPU-4662e770-186a-a14f-9854-e8d235afccef \\
 > "$RC_CODE/overnight_20261212/can_projection_replication_v2.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/can_projection_replication_v2.exit"
"""
    shell = delivery / "can_projection_replication_v2.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for item in [path, shell]:
                sftp.put(str(item), REMOTE_CODE + "/" + item.name)
        receipt = run(
            client,
            "tmux new-session -d -s rua-can-replication-v2-20261212 "
            + shlex.quote("bash " + REMOTE_CODE + "/" + shell.name),
        )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("can_replication_stage_failed")


if __name__ == "__main__":
    main()
