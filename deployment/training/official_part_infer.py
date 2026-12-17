import argparse
import hashlib
import json
import os
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

CLASSES = ("laptop_computer:screen", "mug:handle", "bottle:cap")
SOURCE_BYTES = Path(__file__).read_bytes()
if not hasattr(Image, "LINEAR"):
    Image.LINEAR = Image.Resampling.BILINEAR


def point_from_mask(mask):
    if not mask.any():
        return None
    distances = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)
    y, x = np.unravel_index(distances[1:-1, 1:-1].argmax(), mask.shape)
    return [int(x), int(y)]


def crop_predictions(model, pixels, row, instances, mapping, parents, transform):
    boxes = instances.pred_boxes.tensor.cpu().numpy()
    indices = instances.pred_classes.cpu().numpy()
    scores = instances.scores.cpu().numpy()
    height, width = pixels.shape[:2]
    predictions, calls = [], 0
    for category, category_index in mapping.items():
        candidates = np.flatnonzero((indices == parents[category.split(":")[0]]) & (scores >= 0.3))
        candidates = sorted(candidates, key=lambda i: -scores[i])[:10]
        for parent_id in candidates:
            box = boxes[parent_id]
            dx, dy = (box[2] - box[0]) * 0.15, (box[3] - box[1]) * 0.15
            x0, y0 = max(0, int(np.floor(box[0] - dx))), max(0, int(np.floor(box[1] - dy)))
            x1, y1 = min(width, int(np.ceil(box[2] + dx))), min(height, int(np.ceil(box[3] + dy)))
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            cropped = pixels[y0:y1, x0:x1]
            resized = transform.get_transform(cropped).apply_image(cropped)
            request = {
                "image": torch.as_tensor(np.ascontiguousarray(resized.transpose(2, 0, 1))),
                "height": y1 - y0,
                "width": x1 - x0,
            }
            with torch.inference_mode():
                result = model([request])[0]["instances"].to("cpu")
            calls += 1
            for i in np.flatnonzero(result.pred_classes.numpy() == category_index):
                point = point_from_mask(result.pred_masks[i].numpy())
                if point is None:
                    continue
                part_box = result.pred_boxes.tensor[i].numpy() + [x0, y0, x0, y0]
                predictions.append(
                    {
                        "image_id": row["image_id"],
                        "pixel_sha256": row["pixel_sha256"],
                        "category": category,
                        "confidence": float(result.scores[i]),
                        "bbox_xyxy": part_box.tolist(),
                        "point_xy": [point[0] + x0, point[1] + y0],
                        "parent_bbox_xyxy": box.tolist(),
                        "parent_confidence": float(scores[parent_id]),
                        "parent_association": True,
                        "source": "predicted_parent_crop",
                        "crop_xyxy": [x0, y0, x1, y1],
                    }
                )
    return predictions, calls


def merge_predictions(predictions):
    from torchvision.ops import nms

    kept = []
    for category in CLASSES:
        rows = [r for r in predictions if r["category"] == category]
        if not rows:
            continue
        indices = nms(
            torch.tensor([r["bbox_xyxy"] for r in rows], dtype=torch.float32),
            torch.tensor([r["confidence"] for r in rows], dtype=torch.float32),
            0.5,
        )
        kept.extend(rows[int(index)] for index in indices)
    return kept


def build_paco(root, weights):
    from detectron2.checkpoint import DetectionCheckpointer
    from detectron2.config import LazyConfig, instantiate
    from paco.data.datasets.paco import get_instances_meta

    config = LazyConfig.load(str(root / "configs/mask_rcnn_configs/r50_attr_fpn_100_ep.py"))
    config.model.roi_heads.box_predictor.use_fed_loss = False
    config.model.roi_heads.box_predictor.test_score_thresh = 0.01
    model = instantiate(config.model).cuda().eval()
    incompatible = DetectionCheckpointer(model).load(str(weights))
    names = get_instances_meta("paco_lvis_v1_train")["thing_classes"]
    return model, names, {"load_keys": sorted(incompatible), "input_format": "BGR"}


def build_partglee(root, weights):
    import sys

    os.chdir(root)

    from detectron2.config import get_cfg
    from detectron2.modeling import build_model

    sys.path.insert(0, str(root / "projects/DeepLab"))
    for path in root.parent.parent.glob("paco_detectron/*/projects/DeepLab"):
        sys.path.insert(0, str(path))
    from deeplab import add_deeplab_config

    sys.path.insert(0, str(root / "projects/PartGLEE"))
    from detectron2.projects.partglee import add_partglee_config
    from detectron2.projects.partglee.models._CONSTANTS import PACO_CATEGORIES

    config = get_cfg()
    add_deeplab_config(config)
    add_partglee_config(config)
    config.merge_from_file(str(root / "projects/PartGLEE/configs/Inference/RN50/paco.yaml"))
    config.MODEL.DEVICE = "cuda"
    model = build_model(config)
    checkpoint = torch.load(weights, map_location="cpu", weights_only=False)
    state = checkpoint.get("model", checkpoint)
    incompatible = model.load_state_dict(state, strict=False)
    missing = list(incompatible.missing_keys)
    unexpected = list(incompatible.unexpected_keys)
    if missing:
        raise RuntimeError(f"PartGLEE has unloaded parameters: {missing}")
    names = [row["name"] for row in PACO_CATEGORIES]
    return (
        model.eval(),
        names,
        {
            "missing_keys": missing,
            "unexpected_keys": unexpected,
            "input_format": "RGB",
            "deformable_attention": "upstream PyTorch fallback, CUDA extension unavailable",
        },
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=Path, required=True)
    parser.add_argument("--model", choices=["paco", "partglee"], default="paco")
    parser.add_argument("--parent-crops", action="store_true")
    parser.add_argument("--task-vocabulary", action="store_true")
    parser.add_argument("--mirror-ensemble", action="store_true")
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.parent_crops and args.model != "paco":
        parser.error("Parent crop diagnostic currently supports PACO only")
    if not os.environ.get("CUDA_VISIBLE_DEVICES") or not torch.cuda.is_available():
        raise RuntimeError("An explicitly selected GPU is required")
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "source.py").write_bytes(SOURCE_BYTES)
    from detectron2.data import transforms as T

    torch.manual_seed(20261209)
    torch.set_num_threads(4)
    builder = build_paco if args.model == "paco" else build_partglee
    model, names, details = builder(args.code, args.weights)
    if args.task_vocabulary:
        if args.model != "partglee":
            raise ValueError("Task vocabulary requires PartGLEE")
        names = ["laptop_computer", "mug", "bottle", *CLASSES]
        model.partglee.test_topk_per_image["custom"] = 300
        model.partglee.test_object_inst_num["custom"] = 100
        model.partglee.test_part_inst_num["custom"] = 200
        model.test_topk_per_image = 300
    mapping = {name: names.index(name) for name in CLASSES}
    parents = {name.split(":")[0]: names.index(name.split(":")[0]) for name in CLASSES}
    transform = T.ResizeShortestEdge([800, 800], 1333)
    rows = [json.loads(line) for line in args.inputs.read_text().splitlines() if line]
    predictions, attempts, parent_detections = [], [], []
    details.update(
        model=args.model,
        torch=torch.__version__,
        weights_sha256=hashlib.sha256(args.weights.read_bytes()).hexdigest(),
        script_sha256=hashlib.sha256(SOURCE_BYTES).hexdigest(),
        mapping=mapping,
        parent_mapping=parents,
        input_manifest_sha256=hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        threshold=0.01,
        topk=300,
        resize_short_edge=800,
        resize_max=1333,
        point_strategy="predicted_mask_max_distance",
        parent_strategy="highest confidence predicted matching parent bbox containing point",
        cuda_visible_devices=os.environ["CUDA_VISIBLE_DEVICES"],
        parent_crops=args.parent_crops,
        task_vocabulary=args.task_vocabulary,
        mirror_ensemble=args.mirror_ensemble,
    )
    (args.out / "plan.json").write_text(json.dumps(details, indent=2))
    for row in rows:
        started = time.perf_counter()
        try:
            path = args.data / row["file"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
            rgb = np.asarray(Image.open(path).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
            pixels = rgb[:, :, ::-1] if details["input_format"] == "BGR" else rgb
            pixels = np.ascontiguousarray(pixels)
            resized = transform.get_transform(pixels).apply_image(pixels)
            request = {
                "image": torch.as_tensor(np.ascontiguousarray(resized.transpose(2, 0, 1))),
                "height": rgb.shape[0],
                "width": rgb.shape[1],
            }
            if args.model == "partglee":
                if args.task_vocabulary:
                    request["custom_object_categories"] = names[:3]
                    request["custom_part_categories"] = names[3:]
                else:
                    request["dataset_name"] = "paco"
            torch.cuda.synchronize()
            forward_start = time.perf_counter()
            with torch.inference_mode():
                instances = model([request])[0]["instances"]
                if args.mirror_ensemble:
                    from detectron2.structures import Instances

                    instances = instances.to("cpu")
                    torch.cuda.empty_cache()
                    mirror = dict(request)
                    mirror["image"] = request["image"].flip(-1)
                    mirrored = model([mirror])[0]["instances"].to("cpu")
                    mirrored.pred_boxes.tensor[:, [0, 2]] = (
                        rgb.shape[1] - mirrored.pred_boxes.tensor[:, [2, 0]]
                    )
                    mirrored.pred_masks = mirrored.pred_masks.flip(-1)
                    instances = Instances.cat([instances, mirrored])
            torch.cuda.synchronize()
            forward_s = time.perf_counter() - forward_start
            instances = instances.to("cpu")
            boxes = instances.pred_boxes.tensor.numpy()
            indices = instances.pred_classes.numpy()
            scores = instances.scores.numpy()
            masks = instances.pred_masks.numpy()
            image_parents = [
                {
                    "image_id": row["image_id"],
                    "pixel_sha256": row["pixel_sha256"],
                    "category": category,
                    "confidence": float(scores[i]),
                    "bbox_xyxy": boxes[i].tolist(),
                }
                for category, category_index in parents.items()
                for i in np.flatnonzero(indices == category_index)
            ]
            image_predictions = []
            for category, category_index in mapping.items():
                parent_index = parents[category.split(":")[0]]
                for index in np.flatnonzero(indices == category_index):
                    point = point_from_mask(masks[index])
                    if point is None:
                        continue
                    prediction = {
                        "image_id": row["image_id"],
                        "pixel_sha256": row["pixel_sha256"],
                        "category": category,
                        "confidence": float(scores[index]),
                        "bbox_xyxy": boxes[index].tolist(),
                        "point_xy": point,
                    }
                    parent_candidates = [
                        int(i)
                        for i in np.flatnonzero(indices == parent_index)
                        if boxes[i, 0] <= point[0] < boxes[i, 2]
                        and boxes[i, 1] <= point[1] < boxes[i, 3]
                    ]
                    if parent_candidates:
                        parent_id = max(parent_candidates, key=lambda i: scores[i])
                        prediction["parent_bbox_xyxy"] = boxes[parent_id].tolist()
                        prediction["parent_confidence"] = float(scores[parent_id])
                    prediction["parent_association"] = bool(parent_candidates)
                    image_predictions.append(prediction)
            crop_calls = 0
            if args.parent_crops:
                extra, crop_calls = crop_predictions(
                    model, pixels, row, instances, mapping, parents, transform
                )
                image_predictions = merge_predictions(image_predictions + extra)
                torch.cuda.synchronize()
            elif args.mirror_ensemble:
                image_predictions = merge_predictions(image_predictions)
            predictions.extend(image_predictions)
            parent_detections.extend(image_parents)
            attempt = {
                "image_id": row["image_id"],
                "pixel_sha256": row["pixel_sha256"],
                "status": "ok",
                "latency_s": time.perf_counter() - forward_start,
                "model_forward_s": forward_s,
                "full_image_wall_s": time.perf_counter() - started,
                "crop_calls": crop_calls,
            }
        except Exception as exc:
            attempt = {
                "image_id": row["image_id"],
                "pixel_sha256": row["pixel_sha256"],
                "status": "failed",
                "latency_s": time.perf_counter() - started,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        attempts.append(attempt)
        for name, records in (
            ("predictions", predictions),
            ("attempts", attempts),
            ("parent_detections", parent_detections),
        ):
            (args.out / f"{name}.jsonl").write_text(
                "".join(json.dumps(item) + "\n" for item in records)
            )
        print(json.dumps({"completed": len(attempts), **attempt}), flush=True)
    summary = {
        "images": len(rows),
        "failed_images": sum(row["status"] == "failed" for row in attempts),
        "predictions": len(predictions),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
