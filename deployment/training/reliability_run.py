import argparse
import hashlib
import importlib.metadata
import json
import os
import random
import time
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
os.environ["WANDB_DISABLED"] = "true"
os.environ["YOLO_AUTOINSTALL"] = "false"
import cv2
import numpy as np
import torch
from reliability_score import mask_anchor, score_frame, summarize
from ultralytics import YOLO, settings


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def predict(model, data, rows, classes, out, name):
    details, timings = [], []
    with (out / f"{name}_detections.jsonl").open("w") as handle:
        for index, row in enumerate(rows):
            source = data / row["image"]
            if hashlib.sha256(source.read_bytes()).hexdigest() != row["image_sha256"]:
                raise ValueError("Image digest changed")
            torch.cuda.synchronize()
            started = time.perf_counter()
            result = model.predict(
                str(source),
                conf=0.01,
                iou=0.7,
                imgsz=640,
                device=0,
                retina_masks=True,
                verbose=False,
            )[0]
            torch.cuda.synchronize()
            model_done = time.perf_counter()
            detections = []
            if result.masks is not None:
                masks = result.masks.data.cpu().numpy()
                boxes = result.boxes.xyxy.cpu().numpy()
                categories = result.boxes.cls.cpu().numpy().astype(int)
                confidence = result.boxes.conf.cpu().numpy()
                for mask, box, category, conf in zip(
                    masks, boxes, categories, confidence, strict=True
                ):
                    mask = (
                        cv2.resize(
                            mask, (row["width"], row["height"]), interpolation=cv2.INTER_NEAREST
                        )
                        > 0.5
                    )
                    detections.append(
                        dict(
                            category=classes[category],
                            confidence=float(conf),
                            bbox_xyxy=box.tolist(),
                            anchor_xy=mask_anchor(mask),
                        )
                    )
            timings.append(
                dict(
                    frame_id=row["frame_id"],
                    model_pipeline_s=model_done - started,
                    total_with_anchor_s=time.perf_counter() - started,
                    warm=index >= 3,
                )
            )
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
            details.append((row, detections))
            if index % 50 == 0:
                print(json.dumps(dict(stage=name, frames=index + 1, total=len(rows))), flush=True)
    write(out / f"{name}_timings.json", timings)
    return details


def evaluate(data, predictions, threshold):
    details, negatives = [], []
    for row, detections in predictions:
        truth = np.load(data / row["mask"], allow_pickle=False)["instance_map"]
        details.extend(score_frame(row, truth, detections, threshold))
        present = {i["category"] for i in row["instances"]}
        negatives.append(
            dict(
                frame_id=row["frame_id"],
                false_positive_categories=sorted(
                    {d["category"] for d in detections if d["confidence"] >= threshold} - present
                ),
            )
        )
    summary = summarize(details)
    summary["absent_frames_with_false_positive"] = sum(
        bool(r["false_positive_categories"]) for r in negatives
    )
    summary["frames"] = len(predictions)
    return summary, details, negatives


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    plan = json.loads((args.data / "plan.json").read_text())
    rows = [
        json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines() if line
    ]
    random.seed(20261203)
    np.random.seed(20261203)
    torch.manual_seed(20261203)
    settings.update({"sync": False, "wandb": False, "mlflow": False, "tensorboard": False})
    assert torch.cuda.is_available(), "GPU required"
    assert (
        hashlib.sha256(args.weights.read_bytes()).hexdigest()
        == "1caa81c0195412efa411b632bcfb8c184939dddb6ae41f6a80c41b211ff257c3"
    )
    import yaml

    dataset = dict(
        path=str(args.data), train="images/train", val="images/validation", names=plan["classes"]
    )
    (args.data / "remote_dataset.yaml").write_text(yaml.safe_dump(dataset))
    started = time.perf_counter()
    model = YOLO(str(args.weights))
    model.train(
        data=str(args.data / "remote_dataset.yaml"),
        epochs=plan["epochs"],
        patience=plan["epochs"] + 1,
        imgsz=plan["imgsz"],
        batch=plan["batch"],
        optimizer=plan["optimizer"],
        lr0=plan["lr0"],
        lrf=0.01,
        device=0,
        workers=4,
        seed=20261203,
        deterministic=True,
        amp=False,
        pretrained=True,
        project=str(out),
        name="training",
        exist_ok=False,
        plots=False,
        save=True,
        save_period=-1,
        mosaic=0.5,
        close_mosaic=15,
        mixup=0,
        flipud=0,
        fliplr=0.5,
        degrees=5,
        translate=0.08,
        scale=0.25,
        hsv_h=0.005,
        hsv_s=0.15,
        hsv_v=0.2,
        verbose=False,
    )
    best = out / "training/weights/best.pt"
    model = YOLO(str(best))
    validation = predict(
        model,
        args.data,
        [r for r in rows if r["split"] == "validation"],
        plan["classes"],
        out,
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
    write(
        out / "validation_selection.json",
        dict(
            candidates=candidates,
            selected=selected,
            checkpoint_sha256=hashlib.sha256(best.read_bytes()).hexdigest(),
            test_not_yet_evaluated=True,
        ),
    )
    threshold = selected["threshold"]
    test = predict(
        model, args.data, [r for r in rows if r["split"] == "test"], plan["classes"], out, "test"
    )
    summary, details, negatives = evaluate(args.data, test, threshold)
    write(out / "test_details.json", details)
    write(out / "test_absent.json", negatives)
    write(out / "test_summary.json", summary)
    (out / "best.pt").write_bytes(best.read_bytes())
    import shutil

    shutil.copyfile(out / "training/results.csv", out / "training_results.csv")
    result = dict(
        status="completed",
        model="YOLO11s-seg full fine-tune",
        threshold=threshold,
        validation=selected["summary"],
        test=summary,
        point_threshold_pass=summary["hit_rate"] > 0.9,
        deployment_ready=False,
        real_world_validated=False,
        robot_actions=0,
        wall_s=time.perf_counter() - started,
        checkpoint_sha256=hashlib.sha256(best.read_bytes()).hexdigest(),
        plan_sha256=hashlib.sha256((args.data / "plan.json").read_bytes()).hexdigest(),
        peak_allocated_mib=torch.cuda.max_memory_allocated() / 1024**2,
        versions={
            k: importlib.metadata.version(k)
            for k in ["torch", "torchvision", "ultralytics", "numpy"]
        },
    )
    write(out / "result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
