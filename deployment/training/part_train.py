import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
os.environ["YOLO_AUTOINSTALL"] = "false"
os.environ["WANDB_DISABLED"] = "true"

import cv2
import numpy as np
import torch
from PIL import Image
from ultralytics import YOLO, settings

CLASSES = ("laptop_computer:screen", "mug:handle", "bottle:cap")


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def read_inputs(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def predict(model, data, rows, out, *, class_map=None):
    out.mkdir(parents=True, exist_ok=False)
    predictions, attempts = [], []
    for row in rows:
        path = data / row["file"]
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Image bytes digest mismatch")
        with Image.open(path) as image:
            rgb = np.asarray(image.convert("RGB"))
        if hashlib.sha256(rgb.tobytes()).hexdigest() != row["pixel_sha256"]:
            raise ValueError("Image pixels digest mismatch")
        torch.cuda.synchronize()
        started = time.perf_counter()
        image_predictions = []
        try:
            result = model.predict(
                rgb[:, :, ::-1],
                conf=0.01,
                iou=0.7,
                imgsz=640,
                device=0,
                verbose=False,
                max_det=100,
                retina_masks=True,
            )[0]
            torch.cuda.synchronize()
            latency = time.perf_counter() - started
            boxes = result.boxes.xyxy.cpu().numpy()
            confidence = result.boxes.conf.cpu().numpy()
            indices = result.boxes.cls.cpu().numpy().astype(int)
            for detection_index, (box, score, index) in enumerate(
                zip(boxes, confidence, indices, strict=True)
            ):
                original_name = model.names[int(index)]
                category = class_map.get(original_name) if class_map else original_name
                if category not in CLASSES:
                    continue
                point = [(float(box[0]) + float(box[2])) / 2, (float(box[1]) + float(box[3])) / 2]
                if result.masks is not None:
                    predicted_mask = result.masks.data[detection_index].cpu().numpy()
                    predicted_mask = (
                        cv2.resize(
                            predicted_mask,
                            (rgb.shape[1], rgb.shape[0]),
                            interpolation=cv2.INTER_NEAREST,
                        )
                        > 0.5
                    )
                    if not predicted_mask.any():
                        continue
                    distance = cv2.distanceTransform(
                        np.pad(predicted_mask.astype(np.uint8), 1), cv2.DIST_L2, 5
                    )[1:-1, 1:-1]
                    py, px = np.unravel_index(distance.argmax(), distance.shape)
                    point = [int(px), int(py)]
                image_predictions.append(
                    {
                        "image_id": row["image_id"],
                        "pixel_sha256": row["pixel_sha256"],
                        "category": category,
                        "confidence": float(score),
                        "bbox_xyxy": box.tolist(),
                        "point_xy": point,
                    }
                )
            attempt = {
                "image_id": row["image_id"],
                "pixel_sha256": row["pixel_sha256"],
                "status": "ok",
                "latency_s": time.perf_counter() - started,
                "model_forward_postprocess_s": latency,
            }
            predictions.extend(image_predictions)
        except Exception as exc:
            attempt = {
                "image_id": row["image_id"],
                "pixel_sha256": row["pixel_sha256"],
                "status": "failed",
                "latency_s": time.perf_counter() - started,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        attempts.append(attempt)
    (out / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8"
    )
    (out / "attempts.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in attempts), encoding="utf-8"
    )
    return {
        "images": len(rows),
        "predictions": len(predictions),
        "failed_images": sum(row["status"] == "failed" for row in attempts),
        "inference_total_s": sum(row["latency_s"] for row in attempts),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args()
    if not os.environ.get("CUDA_VISIBLE_DEVICES") or not torch.cuda.is_available():
        raise RuntimeError("An explicitly selected GPU is required")
    args.out.mkdir(parents=True, exist_ok=False)
    random.seed(20261209)
    np.random.seed(20261209)
    torch.manual_seed(20261209)
    settings.update({"sync": False, "wandb": False, "mlflow": False, "tensorboard": False})
    train = read_inputs(args.data / "train_inputs.jsonl")
    val = read_inputs(args.data / "val_inputs.jsonl")
    ordered = sorted(
        val,
        key=lambda row: hashlib.sha256(f"rua.part.holdout.v1/{row['image_id']}".encode()).digest(),
    )
    calibration, test = ordered[::2], ordered[1::2]
    partition = {
        "calibration_image_ids": [r["image_id"] for r in calibration],
        "test_image_ids": [r["image_id"] for r in test],
        "method": "SHA256 rua.part.holdout.v1/image_id order, even calibration, odd test",
        "fixed_before_training": True,
    }
    write(args.out / "partition.json", partition)
    (args.out / "train.txt").write_text(
        "".join(str((args.data / r["file"]).absolute()) + "\n" for r in train)
    )
    (args.out / "calibration.txt").write_text(
        "".join(str((args.data / r["file"]).absolute()) + "\n" for r in calibration)
    )
    import yaml

    config = {
        "path": str(args.data.absolute()),
        "train": str((args.out / "train.txt").absolute()),
        "val": str((args.out / "calibration.txt").absolute()),
        "names": list(CLASSES),
    }
    (args.out / "dataset.yaml").write_text(yaml.safe_dump(config))
    plan = {
        "seed": 20261209,
        "epochs": args.epochs,
        "checkpoint": "fixed_final_epoch_last.pt",
        "threshold_grid": [0.05, 0.1, 0.2, 0.25, 0.35, 0.5],
        "threshold_selection": "calibration point F1, then recall, then higher confidence",
        "test_used_for_training_or_selection": False,
        "weights_sha256": hashlib.sha256(args.weights.read_bytes()).hexdigest(),
        "input_classes": list(CLASSES),
        "point_strategy": "predicted_mask_max_distance_when_available_else_bbox_center",
        "model": "YOLO11s detector/segmenter fine-tuned to three part categories",
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
        "train_images": len(train),
        "calibration_images": len(calibration),
        "test_images": len(test),
    }
    write(args.out / "plan.json", plan)
    started = time.perf_counter()
    model = YOLO(str(args.weights))
    model.train(
        data=str(args.out / "dataset.yaml"),
        epochs=args.epochs,
        patience=args.epochs + 1,
        imgsz=640,
        batch=args.batch,
        device=0,
        workers=4,
        optimizer="AdamW",
        lr0=0.001,
        lrf=0.05,
        pretrained=True,
        seed=20261209,
        deterministic=True,
        amp=False,
        project=str(args.out),
        name="training",
        exist_ok=False,
        plots=False,
        verbose=False,
        save=True,
        save_period=-1,
        mosaic=0.5,
        close_mosaic=10,
        mixup=0,
        scale=0.25,
        translate=0.08,
        degrees=5,
        fliplr=0.5,
        flipud=0,
        hsv_h=0.01,
        hsv_s=0.2,
        hsv_v=0.2,
    )
    train_s = time.perf_counter() - started
    last = args.out / "training/weights/last.pt"
    model = YOLO(str(last))
    summaries = {}
    for name, rows in (("calibration", calibration), ("test", test)):
        summaries[name] = predict(model, args.data, rows, args.out / name)
        print(json.dumps({"phase": name, **summaries[name]}), flush=True)
    write(
        args.out / "result.json",
        {
            "status": "completed_predictions_pending_independent_scoring",
            "training_s": train_s,
            "wall_s": time.perf_counter() - started,
            "checkpoint_sha256": hashlib.sha256(last.read_bytes()).hexdigest(),
            "checkpoint_file": "training/weights/last.pt",
            "predictions": summaries,
            "peak_allocated_mib": torch.cuda.max_memory_allocated() / 1024**2,
            "versions": {"torch": torch.__version__},
            "deployment_ready": False,
            "robot_actions": 0,
            "token_usage": "not_applicable_no_language_model_calls",
        },
    )
    print("PART_TRAIN_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
