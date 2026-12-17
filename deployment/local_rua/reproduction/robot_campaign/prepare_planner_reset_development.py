import hashlib
import json
from pathlib import Path


def main():
    source = Path(__file__).resolve().parent
    out = source.parents[3] / "runs/A_robot_campaign_20261212_v1/planner_reset_delivery_v1"
    out.mkdir(exist_ok=False)
    runner = (source / "resident_experiment.py").read_text("utf-8")
    old = 'str(args.root / "measured_entry.py")'
    if runner.count(old) != 1:
        raise ValueError("resident_runner_transform_not_exact")
    (out / "resident_reset_experiment.py").write_text(
        runner.replace(old, 'str(args.root / "reset_planner_entry.py")'), encoding="utf-8"
    )
    (out / "reset_planner_entry.py").write_bytes((source / "reset_planner_entry.py").read_bytes())
    (out / "manifest.json").write_text(
        json.dumps(
            dict(
                scope="development_only_both_arms_same_supported_planner_seed_reset",
                original_resident_runner_sha256=hashlib.sha256(
                    (source / "resident_experiment.py").read_bytes()
                ).hexdigest(),
                transformation=dict(before=old, after='str(args.root / "reset_planner_entry.py")'),
                files={
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in out.glob("*.py")
                },
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    print(str(out))


if __name__ == "__main__":
    main()
