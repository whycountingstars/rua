import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from deployment.local_rua.evaluation.part_metrics import decode_mask

ROOT = Path(__file__).absolute().parents[2]
SOURCE = ROOT / "runs/A_part_predicted_crops_20261209_v1"
OUT = ROOT / "runs/A_part_predicted_crops_clean_20261209_v1"


def selection(image_id):
    return int(hashlib.sha256(str(image_id).encode()).hexdigest()[:8], 16) % 10 == 0


def expanded_box(box, shape):
    import math

    h, w = shape
    x, y, r, b = box
    return (
        max(0, math.floor(x - 0.15 * (r - x))),
        max(0, math.floor(y - 0.15 * (b - y))),
        min(w, math.ceil(r + 0.15 * (r - x))),
        min(h, math.ceil(b + 0.15 * (b - y))),
    )


def negative_conflicts_with_visible_part(box, part_mask):
    x, y, r, b = expanded_box(box, part_mask.shape)
    return bool(part_mask[y:b, x:r].any())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    source, out = args.source or SOURCE, args.out or OUT
    out.mkdir(exist_ok=False)
    images = {
        r["image_id"]: r
        for r in json.loads((ROOT / "runs/B_part_expanded_20261209_v1/manifest.json").read_bytes())[
            "images"
        ]
    }
    records = [json.loads(line) for line in (source / "samples.jsonl").read_bytes().splitlines()]
    keep, removed, counts = [], [], Counter()
    cache = {}
    for row in records:
        if row["label"]:
            keep.append(True)
            continue
        original = images[row["image_id"]]
        height, width = original["source_image"]["height"], original["source_image"]["width"]
        key = (row["image_id"], row["category"])
        if key not in cache:
            mask = np.zeros((height, width), np.uint8)
            for part in original["parts"]:
                if part["category"] == row["category"]:
                    mask |= decode_mask(part["annotation"]["segmentation"], (height, width))
            cache[key] = mask
        overlaps_part = negative_conflicts_with_visible_part(row["parent_bbox_xyxy"], cache[key])
        keep.append(not overlaps_part)
        if overlaps_part:
            removed.append(row)
    keep = np.array(keep)
    kept_records = [row for row, yes in zip(records, keep, strict=True) if yes]
    for row in kept_records:
        counts[f"{row['category']}/{row['label']}"] += 1
    sizes = {}
    for group, name in ((False, "train"), (True, "selection")):
        indices = np.array([selection(row["image_id"]) == group for row in records])
        mask = keep[indices]
        original = np.load(source / f"{name}.npz")
        np.savez(out / f"{name}.npz", **{key: original[key][mask] for key in original.files})
        sizes[f"{name}_samples"] = int(mask.sum())
    (out / "samples.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in kept_records), encoding="utf-8"
    )
    (out / "removed_conflicting_negatives.json").write_text(
        json.dumps(removed, indent=2), encoding="utf-8"
    )
    summary = dict(
        counts=counts,
        **sizes,
        removed_conflicting_negatives=len(removed),
        limitation=(
            "remaining negatives rely on current annotation exhaustiveness; "
            "absence not expert-certified"
        ),
    )
    summary["input_samples_sha256"] = hashlib.sha256(
        (source / "samples.jsonl").read_bytes()
    ).hexdigest()
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / "source.py").write_bytes(Path(__file__).read_bytes())
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
