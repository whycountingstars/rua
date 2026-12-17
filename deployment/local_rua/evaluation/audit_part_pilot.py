import argparse
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]
EXPECTED_ARCHIVE_SHA = "02ac4edb22c251e07853e6231d69aec3fad0a180f03de2f8c880650322debc80"
LABELS = (
    "laptop_computer:screen",
    "mug:handle",
    "bottle:cap",
    "box:lid",
    "wallet:flap",
    "kettle:handle",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audit_split(archive, split, summary, mask_utils):
    member = f"paco_lvis_v1_{split}.json"
    original = json.loads(archive.read(member))
    path = ROOT / f"data/parts/paco_pilot_v1/paco_parts_{split}.json"
    subset = load(path)
    assert sha(path) == summary["subset_sha256"]
    for key in ("categories", "attributes", "attr_type_to_attr_idxs", "part_categories"):
        assert subset[key] == original[key], key
    categories = {row["id"]: row["name"] for row in original["categories"]}
    annotations = {row["id"]: row for row in original["annotations"]}
    assert len(annotations) == len(original["annotations"])
    images = {row["id"]: row for row in original["images"]}
    expected_parts = {
        row["id"]: row
        for row in original["annotations"]
        if categories[row["category_id"]] in LABELS
    }
    expected_ids = set(expected_parts)
    for part in expected_parts.values():
        parent = annotations[part["obj_ann_id"]]
        assert parent["image_id"] == part["image_id"]
        assert categories[parent["category_id"]] == categories[part["category_id"]].split(":")[0]
        expected_ids.add(parent["id"])
    actual_ids = [row["id"] for row in subset["annotations"]]
    assert len(actual_ids) == len(set(actual_ids))
    assert set(actual_ids) == expected_ids
    assert all(row == annotations[row["id"]] for row in subset["annotations"])
    image_ids = {row["image_id"] for row in expected_parts.values()}
    assert {row["id"] for row in subset["images"]} == image_ids
    assert len(subset["images"]) == len(image_ids)
    assert all(row == images[row["id"]] for row in subset["images"])
    counts = Counter(categories[row["category_id"]] for row in expected_parts.values())
    assert dict(counts) == summary["part_counts"]
    assert len(expected_parts) == summary["part_annotations"] == summary["parent_links_verified"]
    assert len(image_ids) == summary["images"]
    warnings, degenerate, area_mismatches = [], [], []
    valid_counts = Counter()
    for part in expected_parts.values():
        image = images[part["image_id"]]
        x, y, width, height = part["bbox"]
        segmentation = part["segmentation"]
        if isinstance(segmentation, list):
            segmentation = mask_utils.merge(
                mask_utils.frPyObjects(segmentation, image["height"], image["width"])
            )
        elif isinstance(segmentation["counts"], list):
            segmentation = mask_utils.frPyObjects(segmentation, image["height"], image["width"])
        assert segmentation["size"] == [image["height"], image["width"]]
        mask_area = int(mask_utils.area(segmentation))
        if width <= 0 or height <= 0 or part["area"] <= 0 or mask_area == 0:
            degenerate.append(
                {
                    "annotation_id": part["id"],
                    "label": categories[part["category_id"]],
                    "image_id": part["image_id"],
                    "bbox": part["bbox"],
                    "declared_area": part["area"],
                    "decoded_mask_area": mask_area,
                    "exactly_matches_original": part == annotations[part["id"]],
                }
            )
        else:
            valid_counts[categories[part["category_id"]]] += 1
        if mask_area != part["area"]:
            area_mismatches.append(
                {
                    "annotation_id": part["id"],
                    "declared_area": part["area"],
                    "decoded_mask_area": mask_area,
                }
            )
        if x < 0 or y < 0 or x + width > image["width"] or y + height > image["height"]:
            warnings.append({"annotation_id": part["id"], "bbox": part["bbox"]})
    for example in summary["examples"]:
        matching = [
            row
            for row in expected_parts.values()
            if categories[row["category_id"]] == example["label"]
        ]
        assert example["part"] == annotations[example["part"]["id"]]
        assert example["part"]["area"] == max(row["area"] for row in matching)
        assert example["parent"] == annotations[example["part"]["obj_ann_id"]]
        assert example["image"] == images[example["part"]["image_id"]]
    return (
        {
            "split": split,
            "opened_archive_member": member,
            "subset_sha256": sha(path),
            "part_annotations": len(expected_parts),
            "parent_annotations": len(expected_ids - set(expected_parts)),
            "part_counts": dict(counts),
            "images": len(image_ids),
            "tiny_area_lt16": sum(row["area"] < 16 for row in expected_parts.values()),
            "nonempty_mask_and_positive_bbox_counts": dict(valid_counts),
            "degenerate_annotations": degenerate,
            "mask_declared_area_mismatches": area_mismatches,
            "bbox_boundary_warnings": warnings,
            "all_original_annotations_and_fields_exact": True,
        },
        image_ids,
        {row["file_name"] for row in subset["images"]},
    )


def audit_previews(summary, dependencies):
    sys.path.insert(0, str(dependencies.absolute()))
    from pycocotools import mask as mask_utils

    folder = ROOT / "runs/A_part_examples_20261209_v2"
    manifest = load(folder / "manifest.json")
    examples = {row["label"]: row for row in summary["train"]["examples"]}
    receipts = []
    assert {row["label"] for row in manifest} == set(LABELS)
    for row in manifest:
        example = examples[row["label"]]
        path = folder / (row["label"].replace(":", "_") + ".jpg")
        assert sha(path) == row["image_sha256"]
        assert row["part_annotation_id"] == example["part"]["id"]
        assert row["parent_annotation_id"] == example["parent"]["id"]
        assert row["image_id"] == example["image"]["id"]
        assert row["split"] == "train" and row["model_prediction"] is False
        with Image.open(path) as image:
            assert image.size == (example["image"]["width"], example["image"]["height"])
        segmentation = example["part"]["segmentation"]
        assert isinstance(segmentation, dict) and isinstance(segmentation["counts"], str)
        decoded = mask_utils.decode(segmentation)
        assert int(np.count_nonzero(decoded)) == row["mask_pixels"]
        assert decoded.shape == (example["image"]["height"], example["image"]["width"])
        with Image.open(folder / row["overlay"]) as image:
            image.verify()
        receipts.append(
            {
                "label": row["label"],
                "image_sha256": row["image_sha256"],
                "mask_pixels": row["mask_pixels"],
                "model_prediction": False,
            }
        )
    with Image.open(folder / "overview.png") as image:
        image.verify()
    return receipts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.mask_dependencies.absolute()))
    from pycocotools import mask as mask_utils

    summary = load(ROOT / "data/parts/paco_pilot_v1/summary.json")
    path = ROOT / "data/parts/paco_lvis_v1.zip"
    digest = sha(path)
    assert digest == EXPECTED_ARCHIVE_SHA == summary["archive_sha256"]
    reports, ids, names = {}, {}, {}
    with zipfile.ZipFile(path) as archive:
        for split in ("train", "val"):
            reports[split], ids[split], names[split] = audit_split(
                archive, split, summary[split], mask_utils
            )
    assert not ids["train"] & ids["val"]
    assert not names["train"] & names["val"]
    result = {
        "date": "2026-12-09",
        "archive_bytes": path.stat().st_size,
        "archive_sha256": digest,
        "splits": reports,
        "train_val_image_id_overlap": [],
        "train_val_image_filename_overlap": [],
        "archive_members_opened": [f"paco_lvis_v1_{split}.json" for split in ("train", "val")],
        "B_test_split_opened": False,
        "preview_receipts": audit_previews(summary, args.mask_dependencies),
        "limits": [
            "Source annotations, not model predictions or calibrated angle/edge geometry",
            "Full corresponding image pixels absent; near-duplicate leakage not audited",
            "Sparse wallet/kettle validation counts do not estimate robust class reliability",
        ],
        "B_model_or_simulator_calls": 0,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)
    print(
        json.dumps(
            {
                "out": str(args.out),
                "part_links": sum(row["part_annotations"] for row in reports.values()),
                "previews": len(result["preview_receipts"]),
            }
        )
    )


if __name__ == "__main__":
    main()
