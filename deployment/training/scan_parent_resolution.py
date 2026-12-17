import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from part_point_refiner import ROOT

sys.path.insert(0, str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_deps"))
os.environ["YOLO_CONFIG_DIR"] = str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_config")
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

from deployment.local_rua.evaluation.part_metrics import _box_iou  # noqa: E402
from ultralytics import YOLO  # noqa: E402

OUT = ROOT / "runs/A_parent_resolution_20261209_v1"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weight", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sizes", nargs="+", type=int)
    args = parser.parse_args()
    out = args.out or OUT
    out.mkdir(exist_ok=False)
    inputs = ROOT / "runs/A_parent_selection_20261209_v1/inputs/inputs.jsonl"
    manifest_path = ROOT / "runs/A_parent_selection_20261209_v1/manifest.json"
    input_rows = [json.loads(line) for line in inputs.read_bytes().splitlines()]
    manifest = json.loads(manifest_path.read_bytes())
    references = {row["image_id"]: row for row in manifest["images"]}
    weight = args.weight or ROOT / "runs/A_part_deploy_20261209_v1/yolo11s.pt"
    variants = (
        [(size, True) for size in args.sizes]
        if args.sizes
        else [(640, False), (640, True), (960, True), (1280, True)]
    )
    plan = dict(
        variants=variants,
        device="cuda:0",
        detector_sha256=hashlib.sha256(weight.read_bytes()).hexdigest(),
        manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        input_sha256=hashlib.sha256(inputs.read_bytes()).hexdigest(),
        rule=(
            "best macro parent-IoU recall among variants with detector median<=0.04s; "
            "break ties by speed"
        ),
        target_scope="internal selection only; 0.1 confidence; IoU>=0.5; all annotated instances",
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (out / "source.py").write_bytes(Path(__file__).read_bytes())
    summaries = []
    torch.set_num_threads(3)
    for size, half in variants:
        name = f"size{size}_{'fp16' if half else 'fp32'}"
        detector = YOLO(str(weight))
        for _ in range(2):
            detector.predict(
                np.zeros((size, size, 3), np.uint8), device=0, imgsz=size, half=half, verbose=False
            )
        predictions, attempts = [], []
        for row in input_rows:
            path = inputs.parent / row["file"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
            rgb = np.asarray(Image.open(path).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
            torch.cuda.synchronize()
            begin = time.perf_counter()
            try:
                result = detector.predict(
                    rgb[:, :, ::-1].copy(),
                    device=0,
                    imgsz=size,
                    half=half,
                    conf=0.1,
                    classes=[39, 41, 63],
                    verbose=False,
                )[0]
                mapping = {"cup": "mug", "bottle": "bottle", "laptop": "laptop_computer"}
                image_predictions = [
                    dict(
                        image_id=row["image_id"],
                        pixel_sha256=row["pixel_sha256"],
                        category=mapping[result.names[int(box.cls[0])]],
                        bbox_xyxy=box.xyxy[0].tolist(),
                        confidence=float(box.conf[0]),
                    )
                    for box in result.boxes
                ]
                torch.cuda.synchronize()
                elapsed = time.perf_counter() - begin
                predictions.extend(image_predictions)
                attempts.append(
                    dict(
                        image_id=row["image_id"],
                        pixel_sha256=row["pixel_sha256"],
                        status="ok",
                        latency_s=elapsed,
                    )
                )
            except Exception as exc:
                attempts.append(
                    dict(
                        image_id=row["image_id"],
                        pixel_sha256=row["pixel_sha256"],
                        status="failed",
                        latency_s=time.perf_counter() - begin,
                        error=str(exc),
                    )
                )
        counts, total = Counter(), Counter()
        for image_id, original in references.items():
            selected = [p for p in predictions if p["image_id"] == image_id]
            for part in original["parts"]:
                category = part["category"]
                total[category] += 1
                counts[category] += int(
                    any(
                        p["category"] == category.split(":")[0]
                        and _box_iou(p["bbox_xyxy"], part["parent"]["bbox"]) >= 0.5
                        for p in selected
                    )
                )
        by_category = {
            category: dict(hits=counts[category], parts=n, recall=counts[category] / n)
            for category, n in total.items()
        }
        latencies = sorted(row["latency_s"] for row in attempts)
        summary = dict(
            name=name,
            size=size,
            half=half,
            images=len(attempts),
            failures=sum(row["status"] != "ok" for row in attempts),
            by_category=by_category,
            hits=sum(counts.values()),
            parts=sum(total.values()),
            macro_recall=sum(row["recall"] for row in by_category.values()) / len(total),
            median_s=float(np.median(latencies)),
            p95_s=latencies[int(np.ceil(0.95 * len(latencies))) - 1],
        )
        folder = out / name
        folder.mkdir()
        for file, rows in (("parent_detections", predictions), ("attempts", attempts)):
            (folder / f"{file}.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
        (folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        summaries.append(summary)
        print(json.dumps(summary), flush=True)
        del detector
        torch.cuda.empty_cache()
    eligible = [row for row in summaries if row["failures"] == 0 and row["median_s"] <= 0.04]
    result = dict(
        variants=summaries,
        selected=max(eligible, key=lambda row: (row["macro_recall"], -row["median_s"]))
        if eligible
        else None,
    )
    (out / "selection.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(dict(selected=result["selected"])), flush=True)


if __name__ == "__main__":
    main()
