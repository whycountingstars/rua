import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(record, shape, mask_utils):
    segmentation = record["segmentation"]
    if isinstance(segmentation, list):
        segmentation = mask_utils.merge(mask_utils.frPyObjects(segmentation, *shape))
    elif isinstance(segmentation["counts"], list):
        segmentation = mask_utils.frPyObjects(segmentation, *shape)
    mask = mask_utils.decode(segmentation).astype(bool)
    assert mask.shape == shape
    return mask


def bounds(box, shape, padding):
    x, y, width, height = box
    assert all(math.isfinite(value) for value in box)
    assert width > 0 and height > 0
    return [
        max(0, math.floor(x - width * padding)),
        max(0, math.floor(y - height * padding)),
        min(shape[1], math.ceil(x + width * (1 + padding))),
        min(shape[0], math.ceil(y + height * (1 + padding))),
    ]


def distribution(values):
    return {
        key: float(np.percentile(values, percentile))
        for key, percentile in (("min", 0), ("p10", 10), ("p50", 50), ("p90", 90), ("max", 100))
    }


def summarize(rows):
    return {
        "parts": len(rows),
        "unique_parent_instances": len({(row["image_id"], row["parent_id"]) for row in rows}),
        "empty_parent_intersection": sum(row["parent_intersection_pixels"] == 0 for row in rows),
        "parent_intersection_fraction": distribution(
            [row["parent_intersection_fraction"] for row in rows]
        ),
        "crop_loses_part_pixels": sum(row["crop_part_fraction"] < 1 for row in rows),
        "crop_loses_over_10_percent": sum(row["crop_part_fraction"] < 0.9 for row in rows),
        "crop_part_fraction": distribution([row["crop_part_fraction"] for row in rows]),
        "linear_scale_gain": distribution([row["linear_scale_gain"] for row in rows]),
        "full_640_part_short_side": distribution([row["full_640_part_short_side"] for row in rows]),
        "crop_640_retained_short_side": distribution(
            [row["crop_640_retained_short_side"] for row in rows]
        ),
        "full_640_area_equivalent_side": distribution(
            [row["full_640_area_equivalent_side"] for row in rows]
        ),
        "crop_640_area_equivalent_side": distribution(
            [row["crop_640_area_equivalent_side"] for row in rows]
        ),
        "full_640_short_side_below_8": sum(row["full_640_part_short_side"] < 8 for row in rows),
        "crop_640_short_side_below_8": sum(row["crop_640_retained_short_side"] < 8 for row in rows),
        "crops_with_other_annotated_same_class_parent": sum(
            row["other_same_category_parent_parts_in_crop"] > 0 for row in rows
        ),
    }


def audit(manifest, mask_utils, padding):
    images = [
        row for row in manifest["images"] if row["split"] == "train" and row["status"] == "ok"
    ]
    rows = []
    for image in images:
        shape = (image["source_image"]["height"], image["source_image"]["width"])
        decoded = [(part, decode(part["annotation"], shape, mask_utils)) for part in image["parts"]]
        for part, mask in decoded:
            parent = decode(part["parent"], shape, mask_utils)
            ys, xs = np.nonzero(mask)
            assert len(xs) > 0
            x0, y0, x1, y1 = bounds(part["parent"]["bbox"], shape, padding)
            assert x1 > x0 and y1 > y0
            retained = mask[y0:y1, x0:x1]
            retained_y, retained_x = np.nonzero(retained)
            full_scale, crop_scale = 640 / max(shape), 640 / max(x1 - x0, y1 - y0)
            short_side = min(int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
            retained_short_side = (
                min(
                    int(retained_x.max() - retained_x.min() + 1),
                    int(retained_y.max() - retained_y.min() + 1),
                )
                if len(retained_x)
                else 0
            )
            others = {
                other["parent"]["id"]
                for other, other_mask in decoded
                if other["category"] == part["category"]
                and other["parent"]["id"] != part["parent"]["id"]
                and other_mask[y0:y1, x0:x1].any()
            }
            area, intersection = int(mask.sum()), int((mask & parent).sum())
            rows.append(
                {
                    "image_id": image["image_id"],
                    "annotation_id": part["annotation"]["id"],
                    "parent_id": part["parent"]["id"],
                    "category": part["category"],
                    "part_pixels": area,
                    "parent_intersection_pixels": intersection,
                    "parent_intersection_fraction": intersection / area,
                    "crop_xyxy": [x0, y0, x1, y1],
                    "crop_retained_part_pixels": int(retained.sum()),
                    "crop_part_fraction": int(retained.sum()) / area,
                    "linear_scale_gain": crop_scale / full_scale,
                    "full_640_part_short_side": short_side * full_scale,
                    "crop_640_retained_short_side": retained_short_side * crop_scale,
                    "full_640_area_equivalent_side": math.sqrt(area) * full_scale,
                    "crop_640_area_equivalent_side": math.sqrt(int(retained.sum())) * crop_scale,
                    "other_same_category_parent_parts_in_crop": len(others),
                }
            )
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["category"]].append(row)
    return {
        "training_images": len(images),
        "padding_per_side_fraction": padding,
        "resize_long_side": 640,
        "summary": {"all": summarize(rows), **{k: summarize(v) for k, v in grouped.items()}},
        "rows": rows,
        "limits": [
            "Training labels only; validation masks and predictions not decoded or scored",
            "Ground-truth parent boxes are geometry references, not online crop detections",
            "One fixed 10% padding diagnostic; no accuracy or optimal-padding claim",
            "640 resize is ideal continuous geometry, not an actual resized-mask measurement",
            "Bounding extent is not part thickness; sqrt(area) is an additional size proxy",
            "Upsampling enlarges coordinates but creates no new visual information",
            "Other-parent counts cover selected annotations only, not exhaustive negatives",
            "No pixels exported, original labels changed, training, inference or robot actions",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    before = sha(args.manifest)
    sys.path.insert(0, str(args.mask_dependencies.absolute()))
    from pycocotools import mask as mask_utils

    result = audit(json.loads(args.manifest.read_text(encoding="utf-8")), mask_utils, 0.1)
    assert sha(args.manifest) == before
    result["manifest_sha256"] = before
    result["audit_source_sha256"] = sha(Path(__file__))
    result["input_manifest_unchanged"] = True
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps({"out": str(args.out), "summary": result["summary"]}, indent=2))


if __name__ == "__main__":
    main()
