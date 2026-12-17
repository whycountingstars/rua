import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    completed = json.loads((args.training / "result.json").read_text())
    checkpoint = args.training / "selected.pt"
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    if digest != completed["selected_sha256"]:
        raise ValueError("Selected dense checkpoint changed")
    baseline_sha = hashlib.sha256(args.baseline.read_bytes()).hexdigest()
    if baseline_sha != "4e1ac1ebd0b4e243c55d21942d02ed02d2ed0da97848c99196c40378e743c437":
        raise ValueError("Frozen r2 baseline changed")
    frozen = dict(
        dense_sha256=digest,
        dense_threshold=completed["validation"]["threshold"],
        baseline_sha256=baseline_sha,
        baseline_threshold=0.05,
        manifest_sha256=hashlib.sha256((args.data / "manifest.jsonl").read_bytes()).hexdigest(),
        selection_scope="Dense selection only old task8; baseline frozen r2, no test tuning",
        model_calls_before_plan=0,
    )
    (args.out / "frozen_pair.json").write_text(json.dumps(frozen, indent=2))
    for kind, weights, sha, threshold in [
        ("dense", checkpoint, digest, frozen["dense_threshold"]),
        ("yolo", args.baseline, baseline_sha, 0.05),
    ]:
        command = [
            sys.executable,
            str(Path(__file__).with_name("dense_locator_evaluate.py")),
            "--kind",
            kind,
            "--weights",
            str(weights),
            "--sha",
            sha,
            "--threshold",
            str(threshold),
            "--data",
            str(args.data),
            "--out",
            str(args.out / kind),
        ]
        subprocess.run(command, check=True, timeout=1200)
    (args.out / "complete.json").write_text(
        json.dumps(dict(completed=True, frozen=frozen), indent=2)
    )


if __name__ == "__main__":
    main()
