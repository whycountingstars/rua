import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    calibration = json.loads(args.calibration.read_bytes())
    selected = calibration["selected"]
    plan = json.loads((args.run / "plan.json").read_bytes())
    assert plan["checkpoint_sha256"] == calibration["checkpoint_sha256"]
    threshold = selected["threshold"] if selected else None
    rows = [json.loads(line) for line in (args.run / "predictions.jsonl").read_bytes().splitlines()]
    parent_threshold = selected.get("parent_threshold", 0.1) if selected else None
    accepted = [
        row
        for row in rows
        if threshold is not None
        and row["confidence"] >= threshold
        and row.get("parent_confidence", 0) >= parent_threshold
    ]
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in accepted), encoding="utf-8"
    )
    (args.out / "attempts.jsonl").write_bytes((args.run / "attempts.jsonl").read_bytes())
    (args.out / "source.py").write_bytes(Path(__file__).read_bytes())
    (args.out / "plan.json").write_text(
        json.dumps(
            dict(
                threshold=threshold,
                parent_threshold=parent_threshold,
                calibration_sha256=hashlib.sha256(args.calibration.read_bytes()).hexdigest(),
                source_predictions_sha256=hashlib.sha256(
                    (args.run / "predictions.jsonl").read_bytes()
                ).hexdigest(),
                rejection_status="unknown; cannot imply absence or completion",
                preserves_all_original_attempts_and_targets=True,
                annotation_access=False,
                received=len(rows),
                accepted=len(accepted),
                latency=(
                    "reuses measured full-pipeline times; this final filtering cost not measured"
                ),
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(dict(threshold=threshold, received=len(rows), accepted=len(accepted))))


if __name__ == "__main__":
    main()
