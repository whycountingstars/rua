import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import torch
from dense_locator import DenseLocator, decode_dense
from reliability_run import evaluate, predict, write
from reliability_score import summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=["dense", "yolo"], required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if hashlib.sha256(args.weights.read_bytes()).hexdigest() != args.sha:
        raise ValueError("Checkpoint changed after selection")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(4)
    rows = [json.loads(s) for s in (args.data / "manifest.jsonl").read_text().splitlines()]
    if any(r["split"] != "test" for r in rows):
        raise ValueError("Evaluation requires frozen test-only manifest")
    classes = json.loads((args.data / "plan.json").read_text())["classes"]
    write(
        args.out / "protocol.json",
        dict(
            kind=args.kind,
            checkpoint_sha256=args.sha,
            threshold=args.threshold,
            action_control=False,
            manifest_sha256=hashlib.sha256((args.data / "manifest.jsonl").read_bytes()).hexdigest(),
        ),
    )
    if args.kind == "yolo":
        from ultralytics import YOLO

        predictions = predict(YOLO(str(args.weights)), args.data, rows, classes, args.out, "test")
    else:
        saved = torch.load(args.weights, map_location="cpu", weights_only=True)
        if saved["classes"] != classes:
            raise ValueError("Class order mismatch")
        model = DenseLocator(len(classes))
        model.load_state_dict(saved["model"], strict=True)
        model.cuda().eval()
        predictions, timings = [], []
        with torch.inference_mode(), (args.out / "test_detections.jsonl").open("w") as handle:
            for index, row in enumerate(rows):
                source = args.data / row["image"]
                if hashlib.sha256(source.read_bytes()).hexdigest() != row["image_sha256"]:
                    raise ValueError("Image mismatch")
                start = time.perf_counter()
                pixels = cv2.cvtColor(cv2.imread(str(source)), cv2.COLOR_BGR2RGB)
                tensor = torch.from_numpy(pixels).permute(2, 0, 1).unsqueeze(0).cuda().float() / 255
                torch.cuda.synchronize()
                forward_start = time.perf_counter()
                logits = model(tensor)[0]
                torch.cuda.synchronize()
                forward_end = time.perf_counter()
                detections = decode_dense(logits, classes, args.threshold)
                timings.append(
                    dict(
                        frame_id=row["frame_id"],
                        forward_s=forward_end - forward_start,
                        pipeline_s=time.perf_counter() - start,
                        warm=index >= 3,
                    )
                )
                predictions.append((row, detections))
                handle.write(
                    json.dumps(
                        dict(
                            frame_id=row["frame_id"],
                            image_sha256=row["image_sha256"],
                            detections=detections,
                        )
                    )
                    + "\n"
                )
                if index % 100 == 0:
                    print("EVALUATED", index + 1, len(rows), flush=True)
        write(args.out / "test_timings.json", timings)
    summary, details, negatives = evaluate(args.data, predictions, args.threshold)
    lookup = {r["frame_id"]: r for r in rows}
    for detail in details:
        row = lookup[detail["frame_id"]]
        detail["mode"] = row["mode"]
        detail["primary"] = detail["target"] == row["primary_target"]
    modes = {}
    false_visible = []
    for row, detections in predictions:
        for instance in row["instances"]:
            if instance["visible_pixels"]:
                continue
            if any(
                i["category"] == instance["category"] and i["visible_pixels"]
                for i in row["instances"]
            ):
                continue
            false_visible.append(
                dict(
                    frame_id=row["frame_id"],
                    mode=row["mode"],
                    target=instance["target"],
                    false_visible=any(
                        d["category"] == instance["category"]
                        and d["anchor_xy"] is not None
                        and d["confidence"] >= args.threshold
                        for d in detections
                    ),
                )
            )
    for mode in ["native", "low256"]:
        values = [d for d in details if d["mode"] == mode]
        unseen = [r for r in false_visible if r["mode"] == mode]
        frame_groups = {}
        for detail in values:
            frame_groups.setdefault(detail["frame_id"], []).append(detail)
        modes[mode] = dict(
            all=summarize(values),
            primary=summarize([d for d in values if d["primary"]]),
            zero_visible_queries=len(unseen),
            false_visible=sum(r["false_visible"] for r in unseen),
            all_visible_targets_correct_frames=sum(
                all(d["hit"] for d in ds) for ds in frame_groups.values()
            ),
            frames_with_visible_targets=len(frame_groups),
        )
    write(args.out / "test_details.json", details)
    write(args.out / "test_negatives.json", negatives)
    write(args.out / "zero_visible.json", false_visible)
    write(
        args.out / "result.json",
        dict(
            summary=summary,
            modes=modes,
            threshold=args.threshold,
            checkpoint_sha256=args.sha,
            actionable=False,
            scope=(
                "Three synthetic new layouts of historical development families; "
                "no real robot or model-controlled action"
            ),
        ),
    )
    print(json.dumps(modes), flush=True)


if __name__ == "__main__":
    main()
