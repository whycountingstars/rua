import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--extra-covered-targets", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=args.extra_covered_targets)
    jobs = [
        (0, "alphabet_soup_1", "place_in_basket", "train"),
        (1, "cream_cheese_1", "place_in_basket", "train"),
        (2, "salad_dressing_1", "place_in_basket", "train"),
        (4, "ketchup_1", "place_in_basket", "train"),
        (5, "bbq_sauce_1", "place_in_basket", "train"),
        (6, "butter_1", "place_in_basket", "train"),
        (7, "milk_1", "place_in_basket", "train"),
        (0, "alphabet_soup_1", "miss", "train"),
        (8, "chocolate_pudding_1", "place_in_basket", "validation"),
        (9, "orange_juice_1", "place_in_basket", "test"),
    ]
    if args.extra_covered_targets:
        jobs = [
            (6, "orange_juice_1", "place_in_basket", "train"),
            (7, "chocolate_pudding_1", "place_in_basket", "train"),
        ]
    plan = dict(
        stage="r2_dynamic_data_before_model_training",
        jobs=[dict(task=t, target=n, scenario=s, split=split) for t, n, s, split in jobs],
        seed=37,
        size=640,
        stride=8,
        source="truth-guided collection only, no evaluated model actions",
        old_failed_dynamic_task3_never_trained=True,
        validation_task8_and_test_task9_heldout_families_never_train=True,
        training_recipe=dict(
            initial_checkpoint="A_reliability_20261203_terminal/snapshot.pt",
            epochs=24,
            batch=16,
            imgsz=640,
            lr0=0.0003,
            optimizer="AdamW",
            static_train_replay=True,
            threshold_grid=[0.05, 0.1, 0.2, 0.35, 0.5],
            selection="dynamic validation localization only",
            test="New dynamic task9, all frames/all objects; once terminal, no tuning",
        ),
    )
    if args.extra_covered_targets:
        previous = json.loads((args.out / "plan.json").read_text())
        (args.out / "plan_before_extra.json").write_text(json.dumps(previous, indent=2))
        previous["jobs"].extend(plan["jobs"])
        previous["extra_targets_reason"] = (
            "Before r2 inference: cover manipulated val/test categories in train families; "
            "no eval family used for training"
        )
        plan = previous
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    records = (
        json.loads((args.out / "collection.json").read_text()) if args.extra_covered_targets else []
    )
    for task, target, scenario, split in jobs:
        run = args.out / f"{split}_t{task}_{target}_{scenario}"
        command = [
            sys.executable,
            str(ROOT / "deployment/trajectory/collect.py"),
            "--task",
            str(task),
            "--target",
            target,
            "--scenario",
            scenario,
            "--seed",
            "37",
            "--size",
            "640",
            "--stride",
            "8",
            "--max-steps",
            "1100",
            "--capture-all-objects",
            "--out",
            str(run),
        ]
        print(json.dumps(dict(stage="collection_start", run=str(run))), flush=True)
        with (args.out / (run.name + ".log")).open("w") as handle:
            process = subprocess.run(
                command, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, timeout=300
            )
        row = dict(run=str(run), split=split, task=task, exit_code=process.returncode)
        if (run / "result.json").exists():
            row["result"] = json.loads((run / "result.json").read_text())
        records.append(row)
        (args.out / "collection.json").write_text(json.dumps(records, indent=2))
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
