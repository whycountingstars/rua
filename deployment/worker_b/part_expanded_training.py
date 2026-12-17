import argparse
import hashlib
import io
import json
import math
import tarfile
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from part_data import CLASSES
from PIL import Image

SEED = "rua.part_expanded_train.v1"
OLD = Path("runs/B_paco_parts_20261209_v2")
EVAL = Path("runs/B_official_parts_20261209_v1/new_eval_v1")
SOURCE = Path("data/parts/paco_lvis_v1.zip")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def read_split(z, split):
    with z.open(f"paco_lvis_v1_{split}.json") as stream:
        return json.load(stream)


def freeze():
    blocked_ids, blocked_names = set(), set()
    metadata_counts = {}
    with zipfile.ZipFile(SOURCE) as z:
        for split in ["val", "test"]:
            images = read_split(z, split)["images"]
            metadata_counts[split] = len(images)
            blocked_ids.update(i["id"] for i in images)
            blocked_names.update(Path(i["file_name"]).name for i in images)
        source = read_split(z, "train")
    images = {i["id"]: i for i in source["images"]}
    names = {c["id"]: c["name"] for c in source["categories"]}
    anns = {a["id"]: a for a in source["annotations"]}
    parts = defaultdict(list)
    positive = defaultdict(set)
    negative = defaultdict(set)
    for a in anns.values():
        category = names[a["category_id"]]
        if category not in CLASSES:
            continue
        key = a["image_id"]
        parent = anns[a["obj_ann_id"]]
        if parent["image_id"] != key or names[parent["category_id"]] != category.split(":")[0]:
            raise ValueError(f"invalid parent for {a['id']}")
        if not parent["segmentation"] or not a["segmentation"]:
            raise ValueError(f"missing segmentation for {a['id']}")
        x, y, w, h = parent["bbox"]
        width, height = images[key]["width"], images[key]["height"]
        crop = [
            max(0, math.floor(x - 0.15 * w)),
            max(0, math.floor(y - 0.15 * h)),
            min(width, math.ceil(x + 1.15 * w)),
            min(height, math.ceil(y + 1.15 * h)),
        ]
        if not (0 <= crop[0] < crop[2] <= width and 0 <= crop[1] < crop[3] <= height):
            raise ValueError(f"bad crop for {a['id']}")
        positive[category].add(key)
        parts[key].append(
            dict(category=category, annotation=a, parent=parent, parent_crop_xyxy=crop)
        )

    def labels(i, field):
        return sorted(set(names[c] for c in i.get(field, [])).intersection(CLASSES))

    for key, img in images.items():
        for category in labels(img, "neg_category_ids"):
            if key in positive[category]:
                raise ValueError(f"contradictory labels {key} {category}")
            negative[category].add(key)
    selected = defaultdict(list)
    for category in CLASSES:
        for group, pool, limit in [
            ("positive", positive, 600),
            ("explicit_negative", negative, 20),
        ]:
            candidates = [
                i
                for i in pool[category]
                if i not in blocked_ids and Path(images[i]["file_name"]).name not in blocked_names
            ]
            for i in sorted(
                candidates, key=lambda k: sha(f"{SEED}/{category}/{group}/{k}".encode())
            )[:limit]:
                selected[i].append([category, group])
    rows = []
    for key, reasons in sorted(selected.items()):
        img = images[key]
        rows.append(
            dict(
                image_id=key,
                split="train",
                file=f"images/train/{key:012}.jpg",
                source_image=img,
                selected_for=reasons,
                parts=parts[key],
                explicit_negative=labels(img, "neg_category_ids"),
                nonexhaustive=labels(img, "not_exhaustive_category_ids"),
            )
        )
    return dict(
        seed=SEED,
        source_sha256=file_sha(SOURCE),
        counts_official_by_split=metadata_counts,
        train_images=len(images),
        negative_candidates={k: len(v) for k, v in negative.items()},
        excluded_train_images_matching_eval_id_or_basename=sum(
            i in blocked_ids or Path(img["file_name"]).name in blocked_names
            for i, img in images.items()
        ),
        selection=[dict(image_id=r["image_id"], selected_for=r["selected_for"]) for r in rows],
    ), rows


def inspect(raw, row):
    with Image.open(io.BytesIO(raw)) as img:
        meta = row["source_image"]
        if img.format != "JPEG" or img.size != (meta["width"], meta["height"]):
            raise ValueError("metadata differs")
        return sha(raw), sha(img.convert("RGB").tobytes())


def materialize(row, out, cached, blocked):
    key, filename = row["image_id"], row["file"]
    dest = out / filename
    url = "https://s3.amazonaws.com/images.cocodataset.org/" + row["source_image"]["file_name"]
    prior = cached.get(key)
    errors = []
    for attempt in range(3):
        try:
            if prior and (OLD / prior["file"]).exists():
                raw = (OLD / prior["file"]).read_bytes()
                origin = "prior_cache"
            elif dest.exists():
                raw = dest.read_bytes()
                origin = "existing_download"
            else:
                with urllib.request.urlopen(url, timeout=20) as response:
                    raw = response.read()
                origin = "download"
            byte, pixel = inspect(raw, row)
            if origin == "prior_cache" and (
                byte != prior["sha256"] or pixel != prior["pixel_sha256"]
            ):
                raise ValueError("prior cache mismatch")
            if byte in blocked["sha256"] or pixel in blocked["pixel_sha256"]:
                return {
                    **row,
                    "status": "overlaps_evaluation",
                    "sha256": byte,
                    "pixel_sha256": pixel,
                }
            if not dest.exists() or dest.read_bytes() != raw:
                dest.write_bytes(raw)
            return {**row, "status": "ok", "origin": origin, "sha256": byte, "pixel_sha256": pixel}
        except (OSError, ValueError) as err:
            errors.append(str(err))
            if attempt < 2:
                time.sleep(1 + attempt)
    return {**row, "status": "missing", "errors": errors}


def read_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def build(out, workers):
    out.mkdir(parents=True, exist_ok=True)
    (out / "images/train").mkdir(parents=True, exist_ok=True)
    selection, rows = freeze()
    frozen = out / "selection.json"
    if frozen.exists() and json.loads(frozen.read_text()) != selection:
        raise ValueError("selection conflicts with an earlier run")
    write(frozen, selection)
    print("frozen", len(rows), flush=True)
    cached = {r["image_id"]: r for r in read_lines(OLD / "train_inputs.jsonl")}
    refs = read_lines(OLD / "val_inputs.jsonl") + read_lines(EVAL / "inputs.jsonl")
    blocked = {field: {r[field] for r in refs} for field in ("sha256", "pixel_sha256")}
    blocked_ids = {r["image_id"] for r in refs}
    blocked_names = {Path(r["file"]).name for r in refs}
    if any(r["image_id"] in blocked_ids or Path(r["file"]).name in blocked_names for r in rows):
        raise ValueError("local evaluation metadata overlap")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda row: materialize(row, out, cached, blocked), rows))
    seen = set()
    usable, excluded = [], []
    for r in results:
        if r["status"] == "ok" and r["pixel_sha256"] in seen:
            r["status"] = "duplicate_training_pixels"
        if r["status"] == "ok":
            seen.add(r["pixel_sha256"])
            usable.append(r)
        else:
            excluded.append({k: r[k] for k in ("image_id", "status", "errors") if k in r})
    manifest = out / "manifest.json"
    write(
        manifest,
        dict(
            schema=SEED,
            classes=CLASSES,
            crop="parent xyxy exclusive; expand each side by 15%",
            images=usable,
        ),
    )
    package = out / "training.tar"
    with tarfile.open(package.with_suffix(".tmp"), "w") as archive:
        for path in [frozen, manifest] + [out / r["file"] for r in usable]:
            archive.add(path, arcname=path.relative_to(out).as_posix(), recursive=False)
    package.with_suffix(".tmp").replace(package)
    with tarfile.open(package) as archive:
        if set(archive.getnames()) != {"selection.json", "manifest.json"} | {
            r["file"] for r in usable
        }:
            raise ValueError("wrong archive contents")
        for r in usable:
            if inspect(archive.extractfile(r["file"]).read(), r) != (
                r["sha256"],
                r["pixel_sha256"],
            ):
                raise ValueError(f"archive content mismatch {r['image_id']}")
    summary = dict(
        selected=len(rows),
        images=len(usable),
        excluded=excluded,
        eval_pixel_coverage=len(blocked["pixel_sha256"]),
        official_eval_checks=(
            "IDs and basenames all val/test, pixel digests only available "
            "local eval images; near duplicates untested"
        ),
        origin=Counter(r["origin"] for r in usable),
        part_instances=Counter(p["category"] for r in usable for p in r["parts"]),
        positive_images=Counter(c for r in usable for c in {p["category"] for p in r["parts"]}),
        explicit_negative_images=Counter(c for r in usable for c in r["explicit_negative"]),
        selected_strata=Counter(c + "/" + g for r in usable for c, g in r["selected_for"]),
        package_sha256=file_sha(package),
        package_bytes=package.stat().st_size,
    )
    write(out / "verification.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if k != "excluded"}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("runs/B_part_expanded_20261209_v1"))
    parser.add_argument("--workers", type=int, default=24)
    args = parser.parse_args()
    build(args.out, args.workers)
