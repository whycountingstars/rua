import hashlib
import json
import sys
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/worker_b"))
from part_data import CLASSES, download  # noqa: E402

OUT = ROOT / "runs/A_part_official_test_20261209_v1"
PREVIOUS = (
    "runs/B_part_expanded_20261209_v1/manifest.json",
    "runs/B_paco_parts_20261209_v1/manifest.json",
    "runs/B_paco_parts_20261209_v2/manifest.json",
    "runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)


def main():
    OUT.mkdir(exist_ok=False)
    old_ids, old_names, old_pixels = set(), set(), set()
    previous_sha = {}
    for file in PREVIOUS:
        path = ROOT / file
        previous_sha[file] = sha(path.read_bytes())
        for row in json.loads(path.read_bytes())["images"]:
            old_ids.add(row["image_id"])
            old_names.add(Path(row["file"]).name)
            if row.get("pixel_sha256"):
                old_pixels.add(row["pixel_sha256"])
    with zipfile.ZipFile(ROOT / "data/parts/paco_lvis_v1.zip") as archive:
        raw = archive.read("paco_lvis_v1_test.json")
    source = json.loads(raw)
    names = {row["id"]: row["name"] for row in source["categories"]}
    images = {
        row["id"]: row
        for row in source["images"]
        if row["id"] not in old_ids and Path(row["file_name"]).name not in old_names
    }
    annotations = {row["id"]: row for row in source["annotations"]}
    parts = defaultdict(list)
    for part in annotations.values():
        category = names[part["category_id"]]
        if category not in CLASSES or part["image_id"] not in images:
            continue
        parent = annotations[part["obj_ann_id"]]
        assert parent["image_id"] == part["image_id"]
        assert names[parent["category_id"]] == category.split(":")[0]
        parts[part["image_id"]].append(dict(category=category, annotation=part, parent=parent))

    def categories(key, field):
        return sorted(set(names[c] for c in images[key].get(field, [])).intersection(CLASSES))

    selected = defaultdict(list)
    available = {}
    for category in CLASSES:
        positive = [
            key for key, rows in parts.items() if any(p["category"] == category for p in rows)
        ]
        negative = [key for key in images if category in categories(key, "neg_category_ids")]
        available[category] = dict(positive=len(positive), negative=len(negative))
        for group, candidates, limit in (("positive", positive, 20), ("negative", negative, 10)):
            ordered = sorted(
                candidates,
                key=lambda key: sha(f"rua.test.fixed.v1/{group}/{category}/{key}".encode()),
            )
            for key in ordered[:limit]:
                selected[key].append(dict(category=category, group=group))
    rows = [
        dict(
            image_id=key,
            split="test",
            file=f"images/test/{key:012}.jpg",
            source_image=images[key],
            selected_for=selectors,
            parts=sorted(parts[key], key=lambda part: part["annotation"]["id"]),
            explicit_negative=categories(key, "neg_category_ids"),
            nonexhaustive=categories(key, "not_exhaustive_category_ids"),
        )
        for key, selectors in sorted(selected.items())
    ]
    write(
        OUT / "selection.json",
        dict(
            policy=(
                "official test; fixed SHA strata; 20 positive and 10 explicit-negative images/class"
            ),
            source_sha256=sha(raw),
            excluded_manifests_sha256=previous_sha,
            available=available,
            images=[dict(image_id=r["image_id"], selectors=r["selected_for"]) for r in rows],
            training_or_threshold_selection=False,
            near_duplicate_audit="not_run",
            external_pretrained_image_exposure="not_fully_verified",
        ),
    )
    print(json.dumps({"frozen_images": len(rows), "available": available}), flush=True)
    (OUT / "images/test").mkdir(parents=True)
    (OUT / "labels/test").mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda row: download(row, OUT), rows))
    failures = [r["image_id"] for r in results if r["status"] != "ok"]
    write(
        OUT / "manifest.json",
        dict(schema="rua.paco_part_pilot.v1", classes=CLASSES, images=results),
    )
    if failures:
        raise ValueError(f"Keep failed denominator, do not evaluate incomplete inputs: {failures}")
    pixels = [r["pixel_sha256"] for r in results]
    assert not old_pixels.intersection(pixels), "Exact pixel overlap with prior data"
    assert len(set(pixels)) == len(pixels), "Internal exact pixel duplicates"
    inputs = OUT / "inputs"
    inputs.mkdir()
    input_rows = []
    for row in results:
        path = inputs / f"{row['image_id']}.png"
        rgb = Image.open(OUT / row["file"]).convert("RGB")
        assert sha(rgb.tobytes()) == row["pixel_sha256"]
        rgb.save(path)
        assert sha(Image.open(path).convert("RGB").tobytes()) == row["pixel_sha256"]
        input_rows.append(
            dict(
                image_id=row["image_id"],
                file=path.name,
                sha256=sha(path.read_bytes()),
                pixel_sha256=row["pixel_sha256"],
            )
        )
    (inputs / "inputs.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in input_rows), encoding="utf-8"
    )
    write(
        OUT / "verification.json",
        dict(
            images=len(results),
            failures=failures,
            exact_old_pixel_overlap=0,
            internally_repeated_pixels=0,
            canonical_pngs_verified=len(input_rows),
            parts=dict(Counter(p["category"] for r in results for p in r["parts"])),
            negative_queries=dict(Counter(c for r in results for c in r["explicit_negative"])),
            manifest_sha256=sha((OUT / "manifest.json").read_bytes()),
            inputs_sha256=sha((inputs / "inputs.jsonl").read_bytes()),
        ),
    )
    print("FROZEN_TEST_INPUTS_VERIFIED", flush=True)


if __name__ == "__main__":
    main()
