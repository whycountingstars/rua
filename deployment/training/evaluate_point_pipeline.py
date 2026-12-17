import argparse
import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

from part_point_refiner import ROOT, PointRefiner, base

sys.path.insert(0, str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_deps"))
os.environ["YOLO_CONFIG_DIR"] = str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_config")
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from torchvision.ops import nms  # noqa: E402


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--base-model", action="store_true")
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--parents", type=Path, nargs="+")
    parser.add_argument("--yolo", type=Path)
    parser.add_argument("--detector-size", type=int, default=640)
    parser.add_argument("--detector-half", action="store_true")
    args = parser.parse_args()
    if bool(args.parents) == bool(args.yolo):
        parser.error("Choose exactly one upstream object detector source")
    torch.set_num_threads(3)
    args.out.mkdir(parents=True, exist_ok=False)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = (base.Refiner() if args.base_model else PointRefiner()).cuda().eval()
    model.load_state_dict(checkpoint["model"])
    threshold = checkpoint["metrics"]["threshold"]
    classes = {name.split(":")[0]: name for name in base.CLASSES}
    parents = defaultdict(list)
    detector = None
    if args.parents:
        for path in args.parents:
            for row in read(path):
                if row["category"] in classes and row["confidence"] >= 0.1:
                    parents[row["image_id"]].append(row)
    else:
        from ultralytics import YOLO

        detector = YOLO(str(args.yolo))
        detector.predict(
            np.zeros((args.detector_size, args.detector_size, 3), np.uint8),
            device=0,
            imgsz=args.detector_size,
            half=args.detector_half,
            verbose=False,
        )
    base.predict_crops(
        model,
        np.zeros((256, 256, 3), np.uint8),
        [dict(category=base.CLASSES[0], parent_bbox_xyxy=[0, 0, 256, 256], parent_confidence=1)],
        threshold,
    )
    plan = dict(
        checkpoint_sha256=hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),
        checkpoint_selection=checkpoint["metrics"],
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        input_manifest_sha256=hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        parent_sources={
            str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in args.parents or []
        },
        yolo_sha256=hashlib.sha256(args.yolo.read_bytes()).hexdigest() if args.yolo else None,
        parent_threshold=0.1,
        detector_size=args.detector_size,
        detector_half=args.detector_half,
        parent_nms_iou=0.5,
        max_parents_per_category=10,
        latency_scope="object detector + crop head + image conversions + postprocess"
        if detector
        else "crop head + postprocess; excludes object detection",
        latency_excludes=[
            "image file decoding",
            "digest checking",
            "loading",
            "network",
            "robot actions",
            "explicit warmup",
        ],
        annotations_available_to_inference=False,
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (args.out / "source.py").write_bytes(Path(__file__).read_bytes())
    predictions, attempts, all_parents = [], [], []
    for row in read(args.inputs):
        common = dict(image_id=row["image_id"], pixel_sha256=row["pixel_sha256"])
        torch.cuda.synchronize()
        begin = time.perf_counter()
        try:
            path = args.inputs.parent / row["file"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
            rgb = np.asarray(Image.open(path).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
            torch.cuda.synchronize()
            begin = time.perf_counter()
            proposals = parents[row["image_id"]]
            parent_start = begin
            if detector:
                result = detector.predict(
                    rgb[:, :, ::-1].copy(),
                    device=0,
                    imgsz=args.detector_size,
                    half=args.detector_half,
                    conf=0.1,
                    classes=[39, 41, 63],
                    verbose=False,
                )[0]
                name_map = {"cup": "mug", "bottle": "bottle", "laptop": "laptop_computer"}
                proposals = [
                    dict(
                        category=name_map[result.names[int(box.cls[0])]],
                        confidence=float(box.conf[0]),
                        bbox_xyxy=box.xyxy[0].tolist(),
                    )
                    for box in result.boxes
                ]
            torch.cuda.synchronize()
            parent_latency = time.perf_counter() - parent_start
            crops = []
            for category, part_category in classes.items():
                selected = [
                    p for p in proposals if p["category"] == category and p["confidence"] >= 0.1
                ]
                if not selected:
                    continue
                keep = nms(
                    torch.tensor([p["bbox_xyxy"] for p in selected], dtype=torch.float32),
                    torch.tensor([p["confidence"] for p in selected]),
                    0.5,
                )[:10]
                crops.extend(
                    dict(
                        category=part_category,
                        parent_bbox_xyxy=selected[int(i)]["bbox_xyxy"],
                        parent_confidence=selected[int(i)]["confidence"],
                    )
                    for i in keep
                )
            localized = base.predict_crops(model, rgb, crops, threshold)
            torch.cuda.synchronize()
            latency = time.perf_counter() - begin
            predictions.extend({**prediction, **common} for prediction in localized)
            all_parents.extend({**p, **common} for p in proposals)
            attempts.append(
                {
                    **common,
                    "status": "ok",
                    "latency_s": latency,
                    "parent_latency_s": parent_latency,
                    "crops": len(crops),
                }
            )
        except Exception as exc:
            attempts.append(
                {
                    **common,
                    "status": "failed",
                    "latency_s": time.perf_counter() - begin,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    for name, rows in (
        ("predictions", predictions),
        ("attempts", attempts),
        ("parent_detections", all_parents),
    ):
        (args.out / f"{name}.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
    print(
        json.dumps(
            dict(
                images=len(attempts),
                failures=sum(r["status"] != "ok" for r in attempts),
                predictions=len(predictions),
            )
        )
    )


if __name__ == "__main__":
    main()
