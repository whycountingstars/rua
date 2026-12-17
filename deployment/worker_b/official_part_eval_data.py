import argparse
import hashlib
import json
import tarfile
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from part_data import CLASSES, download


def write(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)


def rank(group, category, image_id):
    return hashlib.sha256(f"rua.official.parts.v1/{group}/{category}/{image_id}".encode()).digest()


def freeze(source, previous, out, workers):
    with zipfile.ZipFile(source) as handle:
        raw = handle.read("paco_lvis_v1_val.json")
    document = json.loads(raw)
    old = json.loads(previous.read_text(encoding="utf-8"))["images"]
    previous_ids = {row["image_id"] for row in old}
    previous_digests = {
        field: {row[field] for row in old if row["status"] == "ok"}
        for field in ("sha256", "pixel_sha256")
    }
    names = {row["id"]: row["name"] for row in document["categories"]}
    annotations = {row["id"]: row for row in document["annotations"]}
    images = {row["id"]: row for row in document["images"] if row["id"] not in previous_ids}
    parts = defaultdict(list)
    for row in annotations.values():
        category = names[row["category_id"]]
        if category not in CLASSES or row["image_id"] not in images:
            continue
        parent = annotations[row["obj_ann_id"]]
        if (
            parent["image_id"] != row["image_id"]
            or names[parent["category_id"]] != category.split(":")[0]
        ):
            raise ValueError(f"Invalid parent for annotation {row['id']}")
        parts[row["image_id"]].append({"category": category, "annotation": row, "parent": parent})

    def categories(image_id, field):
        return sorted({names[key] for key in images[image_id].get(field, [])}.intersection(CLASSES))

    selected = defaultdict(list)
    counts = {}
    for category in CLASSES:
        positive = [
            key for key, rows in parts.items() if any(row["category"] == category for row in rows)
        ]
        negative = [
            key
            for key in images
            if key not in parts and category in categories(key, "neg_category_ids")
        ]
        counts[category] = {
            "positive_images_available": len(positive),
            "explicit_negative_images_available": len(negative),
        }
        for group, candidates, limit in [("positive", positive, 20), ("negative", negative, 10)]:
            keys = sorted(candidates, key=lambda key: rank(group, category, key))[:limit]
            for key in keys:
                selected[key].append({"group": group, "category": category})

    rows = [
        {
            "image_id": key,
            "split": "val",
            "file": f"images/val/{key:012}.jpg",
            "source_image": images[key],
            "selected_for": selectors,
            "parts": sorted(parts[key], key=lambda part: part["annotation"]["id"]),
            "explicit_negative": categories(key, "neg_category_ids"),
            "nonexhaustive": categories(key, "not_exhaustive_category_ids"),
        }
        for key, selectors in sorted(selected.items())
    ]
    out.mkdir(parents=True, exist_ok=False)
    (out / "images/val").mkdir(parents=True)
    (out / "labels/val").mkdir(parents=True)
    write(
        out / "selection.json",
        {
            "policy": (
                "PACO LVIS validation only, fixed SHA order by stratum, at most 20 positive and "
                "10 explicit-negative images per category, negatives have no target part "
                "annotations"
            ),
            "source_val_sha256": hashlib.sha256(raw).hexdigest(),
            "prior_manifest_sha256": hashlib.sha256(previous.read_bytes()).hexdigest(),
            "available": counts,
            "images": [{"id": row["image_id"], "selectors": row["selected_for"]} for row in rows],
            "pretraining_exposure": "not_independent_of_official_paco_or_coco_pretraining",
            "near_duplicate_audit": "not_run",
        },
    )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda row: download(row, out), rows))
    write(
        out / "manifest.json",
        {"schema": "rua.paco_part_pilot.v1", "classes": CLASSES, "images": results},
    )
    keys = ("image_id", "file", "sha256", "pixel_sha256")
    usable = [row for row in results if row["status"] == "ok"]
    overlaps = {
        field: sorted({row[field] for row in usable}.intersection(digests))
        for field, digests in previous_digests.items()
    }
    repeated = {
        field: sorted(
            key for key, count in Counter(row[field] for row in usable).items() if count > 1
        )
        for field in previous_digests
    }
    report = {
        "images_planned": len(rows),
        "images_downloaded": len(usable),
        "download_failures": [row["image_id"] for row in results if row["status"] != "ok"],
        "previous_exact_overlap": overlaps,
        "internal_exact_duplicates": repeated,
        "annotation_counts": dict(
            Counter(part["category"] for row in results for part in row["parts"])
        ),
        "explicit_negative_image_counts": dict(
            Counter(category for row in results for category in row["explicit_negative"])
        ),
        "source_filename_prefixes": dict(
            Counter(row["source_image"]["file_name"].split("/")[0] for row in results)
        ),
    }
    write(out / "verification.json", report)
    if report["download_failures"] or any(overlaps.values()) or any(repeated.values()):
        raise ValueError("Frozen evaluation could not be materialized cleanly")
    with (out / "inputs.jsonl").open("x", encoding="utf-8") as handle:
        for row in usable:
            handle.write(json.dumps({key: row[key] for key in keys}) + "\n")
    with tarfile.open(out / "inference_inputs.tar.gz", "x:gz") as archive:
        archive.add(out / "inputs.jsonl", arcname="inputs.jsonl")
        for row in usable:
            archive.add(out / row["file"], arcname=row["file"])
    with (out / "inference_inputs.tar.gz").open("rb") as handle:
        package_sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
    write(out / "package.json", {"package_sha256": package_sha256, "images": len(usable)})
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    freeze(args.source, args.previous, args.out, args.workers)
