import argparse
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from part_data import CLASSES

SOURCE = Path("data/parts/paco_lvis_v1.zip")
CACHED = Path("runs/B_part_expanded_20261209_v1/manifest.json")
PRIOR = (
    CACHED,
    Path("runs/B_paco_parts_20261209_v1/manifest.json"),
    Path("runs/B_paco_parts_20261209_v2/manifest.json"),
    Path("runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json"),
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def selection(image_id):
    return int(sha(str(image_id).encode())[:8], 16) % 10 == 0


def read_split(split):
    with zipfile.ZipFile(SOURCE) as archive:
        raw = archive.read(f"paco_lvis_v1_{split}.json")
    return json.loads(raw), sha(raw)


def write(path, value):
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, indent=2)
        file.write("\n")


def hardneg():
    source, source_sha = read_split("train")
    raw = CACHED.read_bytes()
    cached = {row["image_id"]: row for row in json.loads(raw)["images"] if row["status"] == "ok"}
    by_id = {cat["id"]: cat["name"] for cat in source["categories"]}
    parents = {cat.split(":")[0]: cat for cat in CLASSES}
    negatives = {}
    for image in source["images"]:
        image_id = image["id"]
        if image_id not in cached:
            continue
        negative = set(CLASSES).intersection(by_id[key] for key in image["neg_category_ids"])
        if negative != set(cached[image_id]["explicit_negative"]):
            raise ValueError(f"Cached negative labels differ: {image_id}")
        negatives[image_id] = negative
    if negatives.keys() != cached.keys():
        raise ValueError("Cached IDs outside official training split")
    rows = []
    positives = set()
    for ann in source["annotations"]:
        image_id, name = ann["image_id"], by_id[ann["category_id"]]
        if image_id not in negatives:
            continue
        if name in negatives[image_id]:
            positives.add((image_id, name))
        category = parents.get(name)
        if category not in negatives[image_id] or ann.get("iscrowd"):
            continue
        row = cached[image_id]
        path = (CACHED.parent / row["file"]).resolve(strict=True)
        if sha(path.read_bytes()) != row["sha256"]:
            raise ValueError(f"Cached file SHA differs: {image_id}")
        x, y, w, h = ann["bbox"]
        right, bottom = (
            min(x + w, row["source_image"]["width"]),
            min(y + h, row["source_image"]["height"]),
        )
        left, top = max(x, 0), max(y, 0)
        if not (left < right and top < bottom):
            raise ValueError(f"Invalid parent bbox: {ann['id']}")
        rows.append(
            {
                "image_id": image_id,
                "file": str(path),
                "pixel_sha256": row["pixel_sha256"],
                "sha256": row["sha256"],
                "category": category,
                "parent_bbox_xyxy": [left, top, right, bottom],
                "parent_annotation_id": ann["id"],
                "split": "selection" if selection(image_id) else "train",
            }
        )
    if positives:
        raise ValueError(f"Contradictory official labels: {sorted(positives)[:10]}")
    rows.sort(key=lambda item: (item["image_id"], item["category"], item["parent_annotation_id"]))
    counts = {
        split: {
            cat: sum(r["split"] == split and r["category"] == cat for r in rows) for cat in CLASSES
        }
        for split in ("train", "selection")
    }
    return {
        "schema": "rua.part_hard_negative.v1",
        "source_train_sha256": source_sha,
        "cached_manifest_sha256": sha(raw),
        "cached_images": len(cached),
        "explicit_negative_image_category_counts": {
            cat: sum(cat in cats for cats in negatives.values()) for cat in CLASSES
        },
        "training_split_rule": "int(sha256(str(image_id))[:8], 16) % 10 == 0 -> selection",
        "counts": counts,
        "rows": rows,
    }


def fresh():
    source, source_sha = read_split("val")
    by_id = {cat["id"]: cat["name"] for cat in source["categories"]}
    annotations = {ann["id"]: ann for ann in source["annotations"]}
    blocked = set()
    manifests = {}
    for path in PRIOR:
        raw = path.read_bytes()
        manifests[path.as_posix()] = sha(raw)
        blocked.update(row["image_id"] for row in json.loads(raw)["images"])
    images = {image["id"]: image for image in source["images"] if image["id"] not in blocked}
    parts = defaultdict(list)
    for ann in annotations.values():
        category = by_id[ann["category_id"]]
        if ann["image_id"] not in images or category not in CLASSES or not ann["segmentation"]:
            continue
        parent = annotations[ann["obj_ann_id"]]
        if (
            parent["image_id"] != ann["image_id"]
            or by_id[parent["category_id"]] != category.split(":")[0]
        ):
            raise ValueError(f"Invalid parent association: {ann['id']}")
        parts[ann["image_id"]].append(
            {
                "category": category,
                "annotation_id": ann["id"],
                "parent_annotation_id": parent["id"],
            }
        )
    rows = []
    for image_id, image in sorted(images.items()):
        targets = sorted(parts[image_id], key=lambda part: part["annotation_id"])
        negatives = sorted(
            set(CLASSES).intersection(by_id[key] for key in image["neg_category_ids"])
        )
        if targets or negatives:
            rows.append(
                {
                    "image_id": image_id,
                    "file_name": image["file_name"],
                    "coco_url": image["coco_url"],
                    "parts": targets,
                    "explicit_negative": negatives,
                }
            )
    return {
        "schema": "rua.part_fresh_eval_metadata.v1",
        "source_val_sha256": source_sha,
        "excluded_manifests_sha256": manifests,
        "excluded_image_ids": len(blocked),
        "positive_images": sum(bool(row["parts"]) for row in rows),
        "parts_per_category": dict(
            Counter(part["category"] for row in rows for part in row["parts"])
        ),
        "negative_queries_per_category": dict(
            Counter(cat for row in rows for cat in row["explicit_negative"])
        ),
        "limits": [
            "All eligible images retained. Region presence checked "
            "without decoding pixels or masks.",
            "No image downloads, exact pixel/near duplicate audit, "
            "or model predictions in selection.",
            "PACO validation can overlap official model training or validation exposure.",
        ],
        "images": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["hardneg", "fresh"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = hardneg() if args.mode == "hardneg" else fresh()
    args.out.mkdir(parents=True, exist_ok=False)
    write(args.out / "manifest.json", result)
    print(
        json.dumps({key: value for key, value in result.items() if key not in {"rows", "images"}})
    )


if __name__ == "__main__":
    main()
