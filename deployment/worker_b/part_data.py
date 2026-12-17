import argparse
import hashlib
import io
import json
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

CLASSES = ("laptop_computer:screen", "mug:handle", "bottle:cap")
SCHEMA = "rua.paco_part_pilot.v1"


def load_split(path, split, limit):
    with path.open(encoding="utf-8") as handle:
        source = json.load(handle)
    categories = {row["id"]: row["name"] for row in source["categories"]}
    annotations = {row["id"]: row for row in source["annotations"]}
    images = {row["id"]: row for row in source["images"]}
    parts = defaultdict(list)
    candidates = defaultdict(set)
    for row in annotations.values():
        category = categories[row["category_id"]]
        if category not in CLASSES:
            continue
        image_id = row["image_id"]
        parent = annotations[row["obj_ann_id"]]
        if (
            parent["image_id"] != image_id
            or categories[parent["category_id"]] != category.split(":")[0]
        ):
            raise ValueError(f"Bad parent for annotation {row['id']}")
        if not row.get("segmentation") or not parent.get("segmentation"):
            raise ValueError(f"Missing mask for annotation {row['id']}")
        parts[image_id].append(
            {
                "category": category,
                "annotation": row,
                "parent": parent,
                "parent_category": categories[parent["category_id"]],
            }
        )
        candidates[category].add(image_id)
    chosen = defaultdict(list)
    for category in CLASSES:
        ordered = sorted(
            candidates[category],
            key=lambda image_id: hashlib.sha256(f"{SCHEMA}/{split}/{image_id}".encode()).digest(),
        )
        for image_id in ordered[:limit]:
            chosen[image_id].append(category)
    return [
        {
            "image_id": image_id,
            "split": split,
            "file": f"images/{split}/{image_id:012}.jpg",
            "source_image": images[image_id],
            "selected_for": selectors,
            "parts": sorted(parts[image_id], key=lambda part: part["annotation"]["id"]),
            "explicit_negative": sorted(
                {
                    categories.get(i) for i in images[image_id].get("neg_category_ids", [])
                }.intersection(CLASSES)
            ),
            "nonexhaustive": sorted(
                {
                    categories.get(i)
                    for i in images[image_id].get("not_exhaustive_category_ids", [])
                }.intersection(CLASSES)
            ),
        }
        for image_id, selectors in sorted(chosen.items())
    ]


def yolo_labels(row):
    width = row["source_image"]["width"]
    height = row["source_image"]["height"]
    targets, omitted = [], []
    for part in row["parts"]:
        annotation = part["annotation"]
        x, y, w, h = annotation["bbox"]
        x0, x1 = max(0, x), min(width, x + w)
        y0, y1 = max(0, y), min(height, y + h)
        if x0 >= x1 or y0 >= y1 or annotation.get("iscrowd", 0):
            omitted.append(annotation["id"])
            continue
        cls = CLASSES.index(part["category"])
        box = (
            (x0 + x1) / (2 * width),
            (y0 + y1) / (2 * height),
            (x1 - x0) / width,
            (y1 - y0) / height,
        )
        targets.append(f"{cls} " + " ".join(f"{value:.8f}" for value in box))
    return "\n".join(targets) + "\n", omitted


def download(row, out):
    image = row["source_image"]
    url = f"https://s3.amazonaws.com/images.cocodataset.org/{image['file_name']}"
    path = out / row["file"]
    errors = []
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=16) as response:
                raw = response.read()
            with Image.open(io.BytesIO(raw)) as opened:
                if opened.size != (image["width"], image["height"]) or opened.format != "JPEG":
                    raise ValueError("Image format or dimensions differ from PACO metadata")
                rgb = opened.convert("RGB")
            byte_sha = hashlib.sha256(raw).hexdigest()
            pixel_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
            break
        except (OSError, ValueError) as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            if attempt < 2:
                time.sleep(0.5 * (2**attempt))
    else:
        return {**row, "status": "missing", "errors": errors}
    path.write_bytes(raw)
    labels, omitted = yolo_labels(row)
    label_path = out / "labels" / row["split"] / path.with_suffix(".txt").name
    label_path.write_text(labels, encoding="utf-8")
    return {
        **row,
        "status": "ok",
        "source_url": url,
        "sha256": byte_sha,
        "pixel_sha256": pixel_sha,
        "label_file": label_path.relative_to(out).as_posix(),
        "omitted_yolo_annotation_ids": omitted,
        "errors": errors,
    }


def split_summary(rows):
    downloaded = [row for row in rows if row["status"] == "ok"]
    selectors = Counter(label for row in downloaded for label in row["selected_for"])
    counts = Counter(part["category"] for row in downloaded for part in row["parts"])
    return {
        "selected_images": len(rows),
        "downloaded_images": len(downloaded),
        "download_missing_ids": [row["image_id"] for row in rows if row["status"] != "ok"],
        "selected_for_class": {name: selectors[name] for name in CLASSES},
        "part_instances": {name: counts[name] for name in CLASSES},
        "omitted_yolo_annotation_ids": sorted(
            i for row in downloaded for i in row["omitted_yolo_annotation_ids"]
        ),
    }


def build(source, out, train_per_class, val_per_class, workers):
    out.mkdir(parents=True, exist_ok=False)
    splits = {"train": train_per_class, "val": val_per_class}
    for split in splits:
        for kind in ("images", "labels"):
            (out / kind / split).mkdir(parents=True, exist_ok=False)
    rows = []
    files = {}
    for split, limit in splits.items():
        path = source / f"paco_parts_{split}.json"
        files[split] = {"file": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        rows.extend(load_split(path, split, limit))
    available = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for split in ("val", "train"):
            results = list(
                pool.map(lambda row: download(row, out), (r for r in rows if r["split"] == split))
            )
            available.extend(results)
            print(
                json.dumps(
                    {"split": split, "downloaded": sum(r["status"] == "ok" for r in results)}
                ),
                flush=True,
            )
    results = available
    by_split = {name: [row for row in results if row["split"] == name] for name in splits}
    summary = {name: split_summary(rows) for name, rows in by_split.items()}
    overlap = {}
    for field in ("image_id", "sha256", "pixel_sha256"):
        ids = [{row[field] for row in by_split[name] if row["status"] == "ok"} for name in splits]
        overlap[field] = sorted(ids[0] & ids[1])
    summary["overlap"] = overlap
    summary["pass"] = not any(overlap.values()) and all(row["status"] == "ok" for row in results)
    (out / "manifest.json").write_text(
        json.dumps(
            {"schema": SCHEMA, "classes": CLASSES, "source": files, "images": results},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for split, split_rows in by_split.items():
        inference_rows = [
            {
                "image_id": row["image_id"],
                "file": row["file"],
                "pixel_sha256": row["pixel_sha256"],
                "sha256": row["sha256"],
                "width": row["source_image"]["width"],
                "height": row["source_image"]["height"],
            }
            for row in split_rows
            if row["status"] == "ok"
        ]
        (out / f"{split}_inputs.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in inference_rows), encoding="utf-8"
        )
    (out / "dataset.yaml").write_text(
        "train: images/train\nval: images/val\nnames:\n"
        + "".join(f"  {index}: {json.dumps(name)}\n" for index, name in enumerate(CLASSES)),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2), flush=True)
    if not summary["pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--train-per-class", type=int, default=120)
    parser.add_argument("--val-per-class", type=int, default=30)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    if min(args.train_per_class, args.val_per_class, args.workers) < 1:
        parser.error("limits and worker count must be positive")
    build(args.source, args.out, args.train_per_class, args.val_per_class, args.workers)
