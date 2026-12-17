import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from b4_cuda import pci_bus_id
from b4_geometry import class_nms, fixed_crops, map_detection
from PIL import Image
from ultralytics import YOLO


def write(path, value):
    path.write_text(json.dumps(value, indent=2))


def infer(model, rgb, size):
    result = model.predict(
        rgb[:, :, ::-1].copy(), conf=0.01, iou=0.7, imgsz=size,
        device=0, retina_masks=True, verbose=False,
    )[0]
    detections = []
    if result.masks is None:
        return detections
    for mask, box, category, confidence in zip(
        result.masks.data.cpu().numpy(), result.boxes.xyxy.cpu().numpy(),
        result.boxes.cls.cpu().numpy().astype(int), result.boxes.conf.cpu().numpy(),
        strict=True,
    ):
        mask = cv2.resize(mask, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)
        mask = mask > 0.5
        if not mask.any():
            continue
        distance = cv2.distanceTransform(
            np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5
        )[1:-1, 1:-1]
        y, x = np.unravel_index(distance.argmax(), distance.shape)
        detections.append(dict(
            category=result.names[int(category)], confidence=float(confidence),
            bbox_xyxy=box.tolist(), anchor_xy=[int(x), int(y)],
        ))
    return detections


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    args.out.mkdir(exist_ok=False)
    assert torch.cuda.is_available() and torch.cuda.device_count() == 1
    actual_pci = pci_bus_id()
    assert actual_pci.split(":")[1].lower() == os.environ["B4_EXPECTED_PCI"].lower()
    write(args.out / "cuda_binding.json", dict(
        actual_pci=actual_pci, expected_pci=os.environ["B4_EXPECTED_PCI"],
        visible_devices=os.environ["CUDA_VISIBLE_DEVICES"],
    ))
    checkpoint = Path(plan["checkpoint"])
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == plan["checkpoint_sha256"]
    torch.set_num_threads(4)
    model = YOLO(str(checkpoint))
    started = time.perf_counter()
    cases = plan["conditions"]
    calls, trials = 0, 0
    with (args.out / "predictions.jsonl").open("w") as handle:
        for index, frame in enumerate(plan["frames"]):
            image_path = Path(plan["data"]) / frame["image"]
            assert hashlib.sha256(image_path.read_bytes()).hexdigest() == frame["image_sha256"]
            for condition in cases[index % len(cases):] + cases[:index % len(cases)]:
                torch.cuda.synchronize()
                before = time.perf_counter()
                rgb = np.asarray(Image.open(image_path).convert("RGB"))
                assert hashlib.sha256(rgb.tobytes()).hexdigest() == frame["pixel_sha256"]
                decoded = time.perf_counter()
                if condition == "full640_tiles640":
                    detections = infer(model, rgb, 640)
                    raw_count = len(detections)
                    for crop in fixed_crops(rgb.shape[1], rgb.shape[0]):
                        x0, y0, x1, y1 = crop
                        crop_detections = infer(model, rgb[y0:y1, x0:x1], 640)
                        raw_count += len(crop_detections)
                        for detection in crop_detections:
                            mapped = map_detection(detection, crop, rgb.shape[1], rgb.shape[0])
                            if mapped is not None:
                                detections.append(mapped)
                    before_nms = len(detections)
                    detections = class_nms(detections, 0.5)
                    model_calls = 5
                else:
                    detections = infer(model, rgb, int(condition.removeprefix("full")))
                    raw_count = before_nms = len(detections)
                    model_calls = 1
                torch.cuda.synchronize()
                result = dict(
                    frame_id=frame["frame_id"], image_sha256=frame["image_sha256"],
                    pixel_sha256=frame["pixel_sha256"], condition=condition,
                    detections=detections, raw_detections=raw_count,
                    mapped_before_nms=before_nms, model_calls=model_calls,
                    image_decode_hash_s=decoded - before,
                    latency_s=time.perf_counter() - before,
                    warm=index >= 3,
                )
                handle.write(json.dumps(result) + "\n")
                handle.flush()
                calls += model_calls
                trials += 1
            if index % 10 == 0:
                print(json.dumps(dict(frames=index + 1, total=len(plan["frames"]))), flush=True)
    write(args.out / "complete.json", dict(
        frames=len(plan["frames"]), trials=trials, model_calls=calls,
        expected=len(plan["frames"]) * len(cases), complete=True,
        total_inference_wall_s=time.perf_counter() - started,
        checkpoint_sha256=plan["checkpoint_sha256"],
        cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
        max_allocated_mib=torch.cuda.max_memory_allocated() / 1024**2,
        training=False, robot_actions=0,
    ))
    print("B4_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
