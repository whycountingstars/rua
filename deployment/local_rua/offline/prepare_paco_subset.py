import argparse
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

OFFICIAL_SHA256 = "02ac4edb22c251e07853e6231d69aec3fad0a180f03de2f8c880650322debc80"
LABELS = (
    "laptop_computer:screen",
    "mug:handle",
    "bottle:cap",
    "box:lid",
    "wallet:flap",
    "kettle:handle",
)


def select_parts(document, labels=LABELS):
    categories = {row["id"]: row for row in document["categories"]}
    annotations = {row["id"]: row for row in document["annotations"]}
    images = {row["id"]: row for row in document["images"]}
    parts = [
        row for row in annotations.values() if categories[row["category_id"]]["name"] in labels
    ]
    selected, examples = {}, []
    for part in parts:
        parent = annotations.get(part.get("obj_ann_id"))
        label = categories[part["category_id"]]["name"]
        if (
            parent is None
            or parent["image_id"] != part["image_id"]
            or categories[parent["category_id"]]["name"] != label.split(":")[0]
            or part["image_id"] not in images
        ):
            raise ValueError(f"Invalid parent linkage: annotation {part['id']}")
        selected[part["id"]] = part
        selected[parent["id"]] = parent
    image_ids = {row["image_id"] for row in selected.values()}
    for label in labels:
        candidates = [p for p in parts if categories[p["category_id"]]["name"] == label]
        if not candidates:
            continue
        chosen = max(candidates, key=lambda row: row["area"])
        examples.append(
            {
                "label": label,
                "part": chosen,
                "parent": annotations[chosen["obj_ann_id"]],
                "image": images[chosen["image_id"]],
            }
        )
    result = {
        key: value
        for key, value in document.items()
        if key not in {"annotations", "images", "queries"}
    }
    result.update(
        images=[images[index] for index in sorted(image_ids)],
        annotations=list(selected.values()),
    )
    counts = Counter(categories[row["category_id"]]["name"] for row in parts)
    return result, {
        "part_annotations": len(parts),
        "images": len(image_ids),
        "part_counts": {label: counts[label] for label in labels},
        "parent_links_verified": len(parts),
        "examples": examples,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    digest = hashlib.sha256(args.archive.read_bytes()).hexdigest()
    if digest != OFFICIAL_SHA256:
        raise ValueError("Archive does not match official PACO-LVIS v1 SHA256")
    args.out.mkdir(parents=True, exist_ok=False)
    report, image_ids, image_names = {}, {}, {}
    with zipfile.ZipFile(args.archive) as archive:
        for split in ("train", "val"):
            document = json.loads(archive.read(f"paco_lvis_v1_{split}.json"))
            subset, stats = select_parts(document)
            image_ids[split] = {image["id"] for image in subset["images"]}
            image_names[split] = {image["file_name"] for image in subset["images"]}
            path = args.out / f"paco_parts_{split}.json"
            path.write_text(json.dumps(subset, separators=(",", ":")), encoding="utf-8")
            stats["subset_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            report[split] = stats
            print(
                json.dumps({"split": split, **{k: v for k, v in stats.items() if k != "examples"}}),
                flush=True,
            )
            del document, subset
    overlap = image_ids["train"] & image_ids["val"]
    name_overlap = image_names["train"] & image_names["val"]
    report.update(
        archive_sha256=digest,
        image_id_overlap=sorted(overlap),
        image_filename_overlap=sorted(name_overlap),
        test_split_opened=False,
        image_pixels_downloaded=False,
        model_trained=False,
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if overlap or name_overlap:
        raise ValueError("Training/validation image identity overlap")


if __name__ == "__main__":
    main()
