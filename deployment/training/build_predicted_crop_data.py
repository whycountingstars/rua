import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

from part_point_refiner import ROOT, base

sys.path.insert(0, str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_deps"))
os.environ["YOLO_CONFIG_DIR"] = str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_config")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from ultralytics import YOLO  # noqa: E402

OUT = ROOT / "runs/A_part_predicted_crops_20261209_v1"


def iou_xywh(predicted, original):
    x, y, w, h = original
    a, b, r, d = predicted
    intersection = max(0, min(x + w, r) - max(x, a)) * max(0, min(y + h, d) - max(y, b))
    union = w * h + (r - a) * (d - b) - intersection
    return intersection / union if union > 0 else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weight", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--size", type=int, default=640)
    parser.add_argument("--half", action="store_true")
    args = parser.parse_args()
    out = args.out or OUT
    out.mkdir(exist_ok=False)
    manifest_path = ROOT / "runs/B_part_expanded_20261209_v1/manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    weight = args.weight or ROOT / "runs/A_part_deploy_20261209_v1/yolo11s.pt"
    (out / "plan.json").write_text(
        json.dumps(
            dict(
                training_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                object_detector_sha256=hashlib.sha256(weight.read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                parent_match_iou=0.5,
                detector_threshold=0.1,
                size=args.size,
                detector_half=args.half,
                negatives=(
                    "explicit absence OR category exhaustive and positive parts exist "
                    "but no matched parent"
                ),
                unknown="unannotated non-exhaustive categories are excluded from supervision",
                split="same fixed image SHA internal selection",
                synthetic_negatives=False,
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    (out / "source.py").write_bytes(Path(__file__).read_bytes())
    detector = YOLO(str(weight))
    classes = {"cup": "mug:handle", "bottle": "bottle:cap", "laptop": "laptop_computer:screen"}
    samples = {False: [], True: []}
    ledger, counts = [], Counter()
    for number, row in enumerate(manifest["images"], 1):
        rgb = np.asarray(Image.open(manifest_path.parent / row["file"]).convert("RGB"))
        result = detector.predict(
            rgb[:, :, ::-1].copy(),
            device=0,
            imgsz=args.size,
            half=args.half,
            classes=[39, 41, 63],
            conf=0.1,
            verbose=False,
        )[0]
        for box in result.boxes:
            category = classes[result.names[int(box.cls[0])]]
            predicted = box.xyxy[0].tolist()
            parts = [p for p in row["parts"] if p["category"] == category]
            matches = [p for p in parts if iou_xywh(predicted, p["parent"]["bbox"]) >= 0.5]
            mask = np.zeros(rgb.shape[:2], np.uint8)
            if matches:
                for part in matches:
                    mask |= base.decode_mask(
                        part["annotation"]["segmentation"], rgb.shape[:2]
                    ) & base.decode_mask(part["parent"]["segmentation"], rgb.shape[:2])
                if not mask.any():
                    counts["matched_but_infeasible"] += 1
                    continue
                label = 1
            elif category in row["explicit_negative"] or (
                parts and category not in row["nonexhaustive"]
            ):
                label = 0
            else:
                counts["unknown_unannotated"] += 1
                continue
            x, y, r, b = base.expanded_box(predicted, rgb.shape)
            region = mask[y:b, x:r]
            if r <= x or b <= y or (label and not region.any()):
                counts["empty_crop"] += 1
                continue
            resized = cv2.resize(region.astype("float32"), (256, 256), interpolation=cv2.INTER_AREA)
            samples[base.internal_val(row["image_id"])].append(
                (
                    cv2.resize(rgb[y:b, x:r], (256, 256)),
                    (resized * 255).round().astype("uint8"),
                    base.CLASSES.index(category),
                    label,
                )
            )
            counts[f"{category}/{label}"] += 1
            ledger.append(
                dict(
                    image_id=row["image_id"],
                    category=category,
                    label=label,
                    parent_bbox_xyxy=predicted,
                    parent_confidence=float(box.conf[0]),
                    matched_ids=[p["annotation"]["id"] for p in matches],
                    actual_decoded_pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                )
            )
        if number % 200 == 0:
            print(json.dumps(dict(images=number, counts=counts)), flush=True)
    for group, rows in samples.items():
        if not rows:
            raise ValueError("Empty training or internal selection group")
        rgb, masks, categories, present = zip(*rows, strict=True)
        np.savez(
            out / ("selection.npz" if group else "train.npz"),
            rgb=np.stack(rgb),
            masks=np.stack(masks),
            categories=np.array(categories),
            present=np.array(present),
        )
    (out / "samples.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in ledger), encoding="utf-8"
    )
    (out / "summary.json").write_text(
        json.dumps(
            dict(
                counts=counts,
                train_samples=len(samples[False]),
                selection_samples=len(samples[True]),
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    print("PREDICTED_CROP_TRAIN_DATA_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
