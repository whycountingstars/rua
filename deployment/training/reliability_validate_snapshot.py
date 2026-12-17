import argparse
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
os.environ["YOLO_AUTOINSTALL"] = "false"
import torch
from reliability_run import evaluate, predict, write
from ultralytics import YOLO


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--terminal", action="store_true")
    parser.add_argument("--last", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((args.data / "plan.json").read_text())
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    source = args.training / (
        "training/weights/last.pt" if args.last else "training/weights/best.pt"
    )
    snapshot = args.out / "snapshot.pt"
    for attempt in range(5):
        shutil.copyfile(source, snapshot)
        try:
            checkpoint = torch.load(snapshot, map_location="cpu", weights_only=False)
            epoch = int(checkpoint["epoch"]) + 1
            model = YOLO(str(snapshot))
            break
        except (RuntimeError, EOFError):
            if attempt == 4:
                raise
            time.sleep(1)
    digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    validation = predict(
        model,
        args.data,
        [r for r in rows if r["split"] == "validation"],
        plan["classes"],
        args.out,
        "validation",
    )
    candidates = []
    for threshold in plan["confidence_grid"]:
        summary, _, _ = evaluate(args.data, validation, threshold)
        candidates.append(dict(threshold=threshold, summary=summary))
    selected = max(
        candidates,
        key=lambda p: (
            p["summary"]["hit_rate"],
            -p["summary"]["absent_frames_with_false_positive"],
            p["threshold"],
        ),
    )
    result = dict(
        checkpoint_sha256=digest,
        checkpoint_epoch=epoch,
        validation=selected["summary"],
        threshold=selected["threshold"],
        candidates=candidates,
        test_evaluated=False,
        qualifies_for_early_stop=epoch >= 20 and selected["summary"]["hit_rate"] >= 0.98,
    )
    write(args.out / "validation_selection.json", result)
    if args.terminal:
        assert result["qualifies_for_early_stop"], "Validation stopping gate failed"
        test = predict(
            model,
            args.data,
            [r for r in rows if r["split"] == "test"],
            plan["classes"],
            args.out,
            "test",
        )
        summary, details, negatives = evaluate(args.data, test, selected["threshold"])
        write(args.out / "test_details.json", details)
        write(args.out / "test_absent.json", negatives)
        write(args.out / "test_summary.json", summary)
        result.update(
            test=summary,
            test_evaluated=True,
            point_threshold_pass=summary["hit_rate"] > 0.9,
            deployment_ready=False,
            real_world_validated=False,
            robot_actions=0,
        )
        write(args.out / "result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
