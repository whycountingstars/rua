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
        parent = project / "runs/A_robot_campaign_20261212_v1/anchor_sensor_delivery_v1"
        review = project / "runs/A_robot_campaign_20261212_v1/anchor_sensor_review_v1/review.json"
        verdict = json.loads(review.read_bytes())
        if (
            not verdict["all_initial_frozen_gates_passed"]
            or not verdict["all_later_scope_diagnostics_passed"]
        ):
            raise ValueError("anchor_development_observability_failed")
        delivery = project / "runs/A_robot_campaign_20261212_v1/anchor_confirmation_delivery_v1"
        delivery.mkdir(exist_ok=False)
        plan = json.loads((parent / "manifest.json").read_bytes())
        for name, expected in plan["files_sha256"].items():
            data = (parent / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("anchor_original_development_source_changed")
            (delivery / name).write_bytes(data)
        runner = "anchor_confirmation_experiment.py"
        (delivery / runner).write_bytes((source / runner).read_bytes())
        arms = ["original", "observe_control", "rebind"]
        cases = []
        for index, seed in enumerate(range(160001, 160007)):
            for offset_index, (name, offset) in enumerate(
                [("zero", 0.0), ("minus60", -0.06), ("plus60", 0.06)]
            ):
                rotation = (index + offset_index) % 3
                cases.append(
                    dict(
                        seed=seed,
                        offset_name=name,
                        offset_y=offset,
                        order=arms[rotation:] + arms[:rotation],
                    )
                )
        plan.update(
            frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
            phase="new_layout_confirmation_of_artificial_anchor_translation_robustness",
            seeds=list(range(160001, 160007)),
            planned_policy_episodes=54,
            arms=arms,
            offset_names=["zero", "minus60", "plus60"],
            cases=cases,
            parent_manifest_sha256=hashlib.sha256(
                (parent / "manifest.json").read_bytes()
            ).hexdigest(),
            successful_development_review_sha256=hashlib.sha256(review.read_bytes()).hexdigest(),
            layout_sha256={},
            source_bytes_unchanged_from_sensor_development=True,
            materialize_first_then_copy_same_layout_to_all_nine_cells=True,
            all_planned_invalid_unknown_and_failure_cases_retained=True,
            primary_outcome="native_task_success_paired_by_seed_offset_no_unknown_promotion",
            comparison_scope="frozen_skill_F_and_same_extra_observation_control_not_whole_papers",
            existing_LOGIV_paper_pot_displacement_precedence_explicit=True,
            timing="full_child_prepare_materialization_separate_no_equal_success_ratio_if_success_differs",
            apparatus_additional_scope_gate=dict(
                pot_uncommanded_x_max_m=0.003, pot_uncommanded_z_max_m=0.003
            ),
            no_reset_retune_or_replacement_of_failed_layouts=True,
        )
        plan["files_sha256"][runner] = hashlib.sha256((delivery / runner).read_bytes()).hexdigest()
        (delivery / "manifest.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        print(json.dumps(dict(frozen=True, delivery=str(delivery))))
        return
    delivery = args.deploy.resolve()
    plan = json.loads((delivery / "manifest.json").read_bytes())
    for name, expected in plan["files_sha256"].items():
        if hashlib.sha256((delivery / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_confirmation_delivery_changed:" + name)
    remote = REMOTE_CODE + "/anchor_confirmation_delivery_v1"
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" {shlex.quote(remote + "/anchor_confirmation_experiment.py")} \\
 --root "$RC_CODE" --delivery {shlex.quote(remote)} \\
 --out "$RC_CODE/overnight_20261212/anchor_confirmation_v1" \\
 --uuid GPU-f500bc79-b91d-2603-82e4-6ff7068fa9cf \\
 > "$RC_CODE/overnight_20261212/anchor_confirmation_v1.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/anchor_confirmation_v1.exit"
"""
    shell = delivery / "anchor_confirmation_v1.sh"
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
            "tmux new-session -d -s rua-anchor-confirm-v1-20261212 "
            + shlex.quote("bash " + remote + "/" + shell.name),
        )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("anchor_confirmation_stage_failed")


if __name__ == "__main__":
    main()
