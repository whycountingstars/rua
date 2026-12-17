import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


def decode_mask(segmentation, shape):
    from pycocotools import mask

    if isinstance(segmentation, list):
        segmentation = mask.merge(mask.frPyObjects(segmentation, *shape))
    elif isinstance(segmentation["counts"], list):
        segmentation = mask.frPyObjects(segmentation, *shape)
    if tuple(segmentation["size"]) != shape:
        raise ValueError(f"Annotation mask has shape {segmentation['size']}, expected {shape}")
    return mask.decode(segmentation)


def _finite_vector(values, length):
    return (
        isinstance(values, list)
        and len(values) == length
        and all(type(value) in (float, int) and math.isfinite(value) for value in values)
    )


def _box_iou(predicted, annotated):
    x0, y0, x1, y1 = predicted
    a0, b0, w, h = annotated
    overlap = max(0, min(x1, a0 + w) - max(x0, a0)) * max(0, min(y1, b0 + h) - max(y0, b0))
    union = (x1 - x0) * (y1 - y0) + w * h - overlap
    return overlap / union if union > 0 else 0


def _score_image_category(image, category, detections, attempted):
    parts = [part for part in image["parts"] if part["category"] == category]
    matches = set()
    result = []
    height, width = (image["source_image"][key] for key in ("height", "width"))
    shape = (height, width)
    masks = []
    if detections:
        for part in parts:
            masks.append(
                (
                    decode_mask(part["annotation"]["segmentation"], shape),
                    decode_mask(part["parent"]["segmentation"], shape),
                )
            )
    for prediction in sorted(detections, key=lambda row: -row["confidence"]):
        point_x, point_y = prediction["point_xy"]
        x, y = math.floor(point_x), math.floor(point_y)
        annotation_id = None
        parent_id = None
        if not (0 <= x < width and 0 <= y < height):
            disposition = "out_of_bounds"
        else:
            candidates = [
                i
                for i, (part_mask, parent_mask) in enumerate(masks)
                if part_mask[y, x]
                and parent_mask[y, x]
                and (
                    "parent_bbox_xyxy" not in prediction
                    or _box_iou(prediction["parent_bbox_xyxy"], parts[i]["parent"]["bbox"]) >= 0.5
                )
            ]
            if len(candidates) > 1:
                disposition = "ambiguous"
            elif candidates and candidates[0] not in matches:
                index = candidates[0]
                matches.add(index)
                annotation_id = parts[index]["annotation"]["id"]
                parent_id = parts[index]["parent"]["id"]
                disposition = "hit"
            elif candidates:
                disposition = "duplicate"
            elif category in image.get("explicit_negative", []) or (
                parts and category not in image.get("nonexhaustive", [])
            ):
                disposition = "false_positive"
            else:
                disposition = "annotation_unknown"
        result.append(
            {
                "detection": prediction,
                "disposition": disposition,
                "part_annotation_id": annotation_id,
                "parent_annotation_id": parent_id,
            }
        )
    misses = [row["annotation"]["id"] for index, row in enumerate(parts) if index not in matches]
    return {
        "image_id": image["image_id"],
        "category": category,
        "attempt_status": attempted,
        "annotated_parts": len(parts),
        "detections": result,
        "missed_annotation_ids": misses,
    }


def evaluate(manifest, split, predictions, attempts, threshold, categories=None):
    if manifest.get("schema") != "rua.paco_part_pilot.v1":
        raise ValueError("Unsupported part manifest")
    if not 0 <= threshold <= 1:
        raise ValueError("Threshold must be between 0 and 1")
    names = tuple(categories or manifest["classes"])
    if not set(names) <= set(manifest["classes"]) or len(set(names)) != len(names):
        raise ValueError("Unsupported or duplicate evaluation category")
    selected = {
        image["image_id"]: image
        for image in manifest["images"]
        if image["split"] == split and image["status"] == "ok"
    }
    if not selected:
        raise ValueError("No reference images for this split")
    observed = {}
    for row in attempts:
        image_id = row["image_id"]
        if image_id not in selected or image_id in observed:
            raise ValueError(f"Unexpected or repeated image in attempt ledger: {image_id}")
        if row["pixel_sha256"] != selected[image_id]["pixel_sha256"]:
            raise ValueError(f"Pixel SHA mismatch in attempt ledger: {image_id}")
        if row["status"] not in {"ok", "failed"}:
            raise ValueError(f"Invalid attempt status for image {image_id}")
        latency = row.get("latency_s")
        if latency is not None and (not _finite_vector([latency], 1) or latency < 0):
            raise ValueError(f"Invalid inference latency for image {image_id}")
        observed[image_id] = row
    if set(observed) != set(selected):
        raise ValueError("Attempt ledger must cover every downloaded image in the selected split")
    grouped = defaultdict(list)
    below_threshold = 0
    for row in predictions:
        image_id, category = row["image_id"], row["category"]
        conf = row["confidence"]
        if image_id not in selected or category not in manifest["classes"]:
            raise ValueError(f"Unexpected detection scope: {image_id}, {category}")
        if observed[image_id]["status"] != "ok":
            raise ValueError(f"Detection recorded for failed image {image_id}")
        if not _finite_vector([conf], 1) or not 0 <= conf <= 1:
            raise ValueError("Invalid detection confidence")
        if not _finite_vector(row["point_xy"], 2):
            raise ValueError("Invalid prediction point")
        if "pixel_sha256" in row and row["pixel_sha256"] != selected[image_id]["pixel_sha256"]:
            raise ValueError(f"Pixel SHA mismatch in detection: {image_id}")
        for key in ("bbox_xyxy", "parent_bbox_xyxy"):
            if key not in row:
                continue
            box = row[key]
            if not _finite_vector(box, 4) or box[0] >= box[2] or box[1] >= box[3]:
                raise ValueError(f"Invalid {key}")
        if category not in names:
            continue
        if conf >= threshold:
            grouped[image_id, category].append(row)
        else:
            below_threshold += 1
    cases = [
        _score_image_category(image, cat, grouped[image_id, cat], observed[image_id]["status"])
        for image_id, image in sorted(selected.items())
        for cat in names
    ]
    latencies = sorted(
        row["latency_s"] for row in observed.values() if row.get("latency_s") is not None
    )
    return {
        "schema": "rua.part_metrics.v1",
        "split": split,
        "threshold": threshold,
        "images": len(selected),
        "failed_images": sum(row["status"] == "failed" for row in observed.values()),
        "below_threshold": below_threshold,
        "latency_s": {
            "count": len(latencies),
            "median": statistics.median(latencies) if latencies else None,
            "p95_nearest_rank": latencies[math.ceil(0.95 * len(latencies)) - 1]
            if latencies
            else None,
        },
        "overall": summarize(cases),
        "by_category": {
            cat: summarize(case for case in cases if case["category"] == cat) for cat in names
        },
        "cases": cases,
    }


def summarize(cases):
    cases = list(cases)
    totals = Counter(d["disposition"] for row in cases for d in row["detections"])
    annotated_parts = sum(case["annotated_parts"] for case in cases)
    hits = totals["hit"]
    false_positives = sum(totals[key] for key in ("false_positive", "duplicate", "out_of_bounds"))
    queried_positives = [row for row in cases if row["annotated_parts"]]
    return {
        "annotated_parts": annotated_parts,
        "hits": hits,
        "misses": annotated_parts - hits,
        "point_recall": hits / annotated_parts if annotated_parts else None,
        "known_false_positives": false_positives,
        "precision_on_adjudicable_detections": hits / (hits + false_positives)
        if hits + false_positives
        else None,
        "ambiguous_detections": totals["ambiguous"],
        "annotation_unknown_detections": totals["annotation_unknown"],
        "positive_image_category_queries": len(queried_positives),
        "positive_image_category_no_result": sum(
            not row["detections"] for row in queried_positives
        ),
        "positive_image_category_attempt_failed": sum(
            row["attempt_status"] == "failed" for row in queried_positives
        ),
        "dispositions": dict(totals),
    }


def read_jsonl(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--attempts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path)
    parser.add_argument("--split", choices=("train", "val"), default="val")
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--category", action="append")
    args = parser.parse_args()
    if args.mask_dependencies:
        sys.path.insert(0, str(args.mask_dependencies.resolve()))
    report = evaluate(
        json.loads(args.manifest.read_text(encoding="utf-8")),
        args.split,
        read_jsonl(args.predictions),
        read_jsonl(args.attempts),
        args.threshold,
        args.category,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, indent=2))


if __name__ == "__main__":
    main()
