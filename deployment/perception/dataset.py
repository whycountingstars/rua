import hashlib
import json
from pathlib import Path

import numpy as np


def pixel_hash(rgb):
    return hashlib.sha256(np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()).hexdigest()


def split_for(group):
    bucket = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) % 100
    return "train" if bucket < 80 else "validation" if bucket < 90 else "test"


def absent_target(object_names):
    names = " ".join(object_names).lower()
    candidates = {
        "coffee_mug_1": ("mug", "cup"),
        "banana_1": ("banana",),
        "tennis_ball_1": ("ball",),
    }
    for target, aliases in candidates.items():
        if not any(alias in names for alias in aliases):
            return target
    return None


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_jsonl(path):
    return [
        json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line
    ]


def write_jsonl(path, records):
    Path(path).write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8"
    )


def mask_geometry(mask):
    rows, cols = np.nonzero(mask)
    if not len(rows):
        return None, None
    height, width = mask.shape
    centroid = np.array([rows.mean(), cols.mean()])
    index = np.argmin((rows - centroid[0]) ** 2 + (cols - centroid[1]) ** 2)
    bbox = [
        cols.min() / width,
        rows.min() / height,
        (cols.max() + 1) / width,
        (rows.max() + 1) / height,
    ]
    anchor = [cols[index] / (width - 1), rows[index] / (height - 1)]
    return [float(v) for v in bbox], [float(v) for v in anchor]


def validate_groups(rows):
    groups, images, samples = {}, {}, set()
    for row in rows:
        if row["sample_id"] in samples:
            raise ValueError("Duplicate sample_id")
        samples.add(row["sample_id"])
        split = row["split"]
        if split not in {"train", "validation", "test"}:
            raise ValueError("Unknown split")
        group = row["split_group"]
        image = row["input"]["pixel_sha256"]
        if groups.setdefault(group, split) != split or images.setdefault(image, split) != split:
            raise ValueError("Trajectory or identical image leaked across splits")


def load_dataset(path):
    path = Path(path)
    rows = read_jsonl(path)
    validate_groups(rows)
    return path.parent, rows
