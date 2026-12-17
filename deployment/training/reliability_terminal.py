import argparse
import hashlib
import json
from pathlib import Path

from reliability_run import evaluate, predict, write
from ultralytics import YOLO


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    selection = json.loads((args.out / "validation_selection.json").read_text())
    checkpoint = args.out / "snapshot.pt"
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == selection["checkpoint_sha256"]
    assert selection["qualifies_for_early_stop"]
    assert not (args.out / "test_detections.jsonl").exists(), "Test already started"
    plan = json.loads((args.data / "plan.json").read_text())
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    model = YOLO(str(checkpoint))
    predictions = predict(
        model,
        args.data,
        [r for r in rows if r["split"] == "test"],
        plan["classes"],
        args.out,
        "test",
    )
    summary, details, negatives = evaluate(args.data, predictions, selection["threshold"])
    write(args.out / "test_details.json", details)
    write(args.out / "test_absent.json", negatives)
    write(args.out / "test_summary.json", summary)
    result = dict(
        **selection,
        test=summary,
        point_threshold_pass=summary["hit_rate"] > 0.9,
        deployment_ready=False,
        real_world_validated=False,
        robot_actions=0,
        stopping_rule="Validation-only amendment before first test; exact own training stopped",
        checkpoint_sha256_verified=True,
    )
    result["test_evaluated"] = True
    write(args.out / "result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
