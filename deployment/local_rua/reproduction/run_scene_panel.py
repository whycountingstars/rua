import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = Path(__file__).with_name("scene_probe.py")
    panel_path = ROOT / "runs/A_repro_20261211_preflight_v2/task_panel.json"
    panel = json.loads(panel_path.read_text("utf-8"))
    config = ROOT / "deployment/libero_config/config.yaml"
    sources = json.loads((panel_path.parent / "source_hashes.json").read_text("utf-8")) | {
        str(config.relative_to(ROOT)): sha(config)
    }
    plan = dict(
        schema="rua.reproduction.scene_panel.v1",
        created_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        cases=[dict(suite=row["suite"], task=row["task"]) for row in panel],
        initial_indices=[0, 1, 2],
        missing_index_behavior="retain_missing_no_modulo_or_replacement",
        repeat_initial_index=0,
        reset_seed=0,
        settle_control_steps=15,
        settle_action=[0, 0, 0, 0, 0, 0, -1],
        score_oracle_is_not_policy_input=True,
        policy_episodes=0,
        model_calls=0,
        snapshot_binding="prospective_before_any_future_model_prediction",
        source_hashes=sources,
        probe_source_sha256=sha(source),
        panel_sha256=sha(panel_path),
        pairwise_threshold_m=0.01,
        identity_association_and_relations_not_implemented=True,
    )
    save(args.out / "plan.json", plan)
    (args.out / source.name).write_bytes(source.read_bytes())
    (args.out / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    resource = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,name,memory.used,utilization.gpu",
            "--format=csv,noheader",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    save(
        args.out / "resource_before.json",
        dict(returncode=resource.returncode, output=resource.stdout, error=resource.stderr),
    )
    completed = []
    for row in panel:
        stem = f"{row['suite']}_t{row['task']}"
        print("START", stem, flush=True)
        command = [
            sys.executable,
            str(source),
            "--suite",
            row["suite"],
            "--task",
            str(row["task"]),
            "--out",
            str(args.out / stem),
        ]
        with (args.out / f"{stem}.log").open("wb") as log:
            try:
                proc = subprocess.run(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=150,
                    env=os.environ | {"PYTHONUTF8": "1"},
                    check=False,
                )
                receipt = dict(case=stem, returncode=proc.returncode)
            except subprocess.TimeoutExpired:
                receipt = dict(case=stem, returncode=None, timeout=True)
        completed.append(receipt)
        save(args.out / "progress.json", completed)
        print("FINISHED", json.dumps(receipt), flush=True)
    save(
        args.out / "run_receipt.json",
        dict(
            attempts=completed,
            source_files_unchanged=all(sha(ROOT / key) == value for key, value in sources.items()),
            probe_source_unchanged=sha(source) == plan["probe_source_sha256"],
        ),
    )


if __name__ == "__main__":
    main()
