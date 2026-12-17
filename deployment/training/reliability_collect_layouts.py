import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    jobs = [
        dict(task=3, target="bbq_sauce_1", layout_seed=131),
        dict(task=8, target="chocolate_pudding_1", layout_seed=197),
        dict(task=9, target="orange_juice_1", layout_seed=251),
    ]
    plan = dict(
        jobs=jobs,
        seed=43,
        size=640,
        stride=8,
        scenario="place_in_basket",
        scope="Three new synthetic layouts in old development families, not new scene families",
        test_policy=(
            "Freeze checkpoint/threshold on old task8 only before any calls on these images"
        ),
        actions="Simulator truth-guided data collection, no model-controlled actions",
        collector_sha256=hashlib.sha256(
            (ROOT / "deployment/trajectory/collect.py").read_bytes()
        ).hexdigest(),
        layout_sha256=hashlib.sha256(
            (ROOT / "deployment/trajectory/layout.py").read_bytes()
        ).hexdigest(),
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    results = []
    for job in jobs:
        out = args.out / f"test_t{job['task']}_layout{job['layout_seed']}"
        argv = [
            sys.executable,
            str(ROOT / "deployment/trajectory/collect.py"),
            "--task",
            str(job["task"]),
            "--target",
            job["target"],
            "--seed",
            "43",
            "--layout-seed",
            str(job["layout_seed"]),
            "--size",
            "640",
            "--stride",
            "8",
            "--max-steps",
            "1100",
            "--capture-all-objects",
            "--scenario",
            "place_in_basket",
            "--out",
            str(out),
        ]
        print("COLLECT", out.name, flush=True)
        with (args.out / f"{out.name}.log").open("w") as handle:
            process = subprocess.run(
                argv, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, timeout=360
            )
        results.append(
            dict(run=str(out), exit_code=process.returncode, task=job["task"], split="test")
        )
        (args.out / "collection.json").write_text(json.dumps(results, indent=2))
        print(json.dumps(results[-1]), flush=True)


if __name__ == "__main__":
    main()
