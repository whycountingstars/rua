import argparse
import hashlib
import io
import json
import math
import sys
import tarfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from .audit_part_training_results import make_references, score


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit_dataset(data, old_manifest, archive_path, mask_utils):
    manifest, previous, selection = (
        load(data / "manifest.json"),
        load(old_manifest),
        load(data / "selection.json"),
    )
    with zipfile.ZipFile(archive_path) as archive:
        raw = archive.read("paco_lvis_v1_val.json")
    assert sha(raw) == selection["source_val_sha256"]
    assert sha(old_manifest.read_bytes()) == selection["prior_manifest_sha256"]
    document = json.loads(raw)
    source_images = {row["id"]: row for row in document["images"]}
    annotations = {row["id"]: row for row in document["annotations"]}
    categories = {row["id"]: row["name"] for row in document["categories"]}
    old_ids = {row["image_id"] for row in previous["images"]}
    by_image = defaultdict(list)
    for annotation in annotations.values():
        if categories[annotation["category_id"]] in manifest["classes"]:
            by_image[annotation["image_id"]].append(annotation)
    available = {i: row for i, row in source_images.items() if i not in old_ids}
    expected_selectors = defaultdict(list)
    for category in manifest["classes"]:
        positive = [
            i
            for i in available
            if any(categories[a["category_id"]] == category for a in by_image[i])
        ]
        negative = [
            i
            for i, image in available.items()
            if not by_image[i]
            and category in {categories[c] for c in image.get("neg_category_ids", [])}
        ]
        assert len(positive) == selection["available"][category]["positive_images_available"]
        assert (
            len(negative) == selection["available"][category]["explicit_negative_images_available"]
        )
        for group, candidates, limit in (("positive", positive, 20), ("negative", negative, 10)):
            ordered = sorted(
                candidates,
                key=lambda i: hashlib.sha256(
                    f"rua.official.parts.v1/{group}/{category}/{i}".encode()
                ).digest(),
            )
            for image_id in ordered[:limit]:
                expected_selectors[image_id].append({"group": group, "category": category})
    actual = {row["image_id"]: row for row in manifest["images"]}
    assert set(actual) == set(expected_selectors)
    assert selection["images"] == [
        {"id": i, "selectors": expected_selectors[i]} for i in sorted(expected_selectors)
    ]
    byte_digests, pixel_digests = [], []
    for image_id, image in actual.items():
        assert image["status"] == "ok" and image["split"] == "val"
        assert image["source_image"] == source_images[image_id]
        assert image["selected_for"] == expected_selectors[image_id]
        for field, source in (
            ("explicit_negative", "neg_category_ids"),
            ("nonexhaustive", "not_exhaustive_category_ids"),
        ):
            assert image[field] == sorted(
                {categories[c] for c in source_images[image_id].get(source, [])}
                & set(manifest["classes"])
            )
        assert [part["annotation"]["id"] for part in image["parts"]] == sorted(
            annotation["id"] for annotation in by_image[image_id]
        )
        for part in image["parts"]:
            annotation = annotations[part["annotation"]["id"]]
            assert part["annotation"] == annotation
            assert part["parent"] == annotations[annotation["obj_ann_id"]]
            assert part["parent"]["image_id"] == image_id
            assert categories[annotation["category_id"]] == part["category"]
            assert categories[part["parent"]["category_id"]] == part["category"].split(":")[0]
        raw = (data / image["file"]).read_bytes()
        assert sha(raw) == image["sha256"]
        with Image.open(io.BytesIO(raw)) as opened:
            pixels = np.asarray(opened.convert("RGB"))
        source = source_images[image_id]
        assert pixels.shape == (source["height"], source["width"], 3)
        assert sha(pixels.tobytes()) == image["pixel_sha256"]
        byte_digests.append(image["sha256"])
        pixel_digests.append(image["pixel_sha256"])
    assert len(set(byte_digests)) == len(actual) == len(set(pixel_digests))
    old_bytes = {row["sha256"] for row in previous["images"] if row["status"] == "ok"}
    old_pixels = {row["pixel_sha256"] for row in previous["images"] if row["status"] == "ok"}
    assert not (set(byte_digests) & old_bytes or set(pixel_digests) & old_pixels)
    package = data / "inference_inputs.tar.gz"
    assert sha(package.read_bytes()) == load(data / "package.json")["package_sha256"]
    inputs = [json.loads(line) for line in (data / "inputs.jsonl").read_text().splitlines()]
    assert [row["image_id"] for row in inputs] == list(actual)
    for row in inputs:
        assert set(row) == {"image_id", "file", "sha256", "pixel_sha256"}
        assert row == {key: actual[row["image_id"]][key] for key in row}
    with tarfile.open(package) as archive:
        members = archive.getmembers()
        assert all(member.isfile() for member in members)
        assert len(members) == len(inputs) + 1
        assert {m.name for m in members} == {"inputs.jsonl"} | {row["file"] for row in inputs}
        for member in members:
            assert archive.extractfile(member).read() == (data / member.name).read_bytes()
    references = make_references(list(actual.values()), mask_utils)
    return (
        manifest,
        references,
        {
            "images": len(actual),
            "original_annotation_and_parent_pairs": sum(
                len(row["parts"]) for row in actual.values()
            ),
            "annotations_by_category": dict(
                Counter(part["category"] for image in actual.values() for part in image["parts"])
            ),
            "negative_queries_by_category": dict(
                Counter(
                    category for image in actual.values() for category in image["explicit_negative"]
                )
            ),
            "selectors": dict(
                Counter(s["group"] for image in actual.values() for s in image["selected_for"])
            ),
            "all_source_fields_equal_original_val": True,
            "fixed_sha_selection_reproduced": True,
            "file_and_rgb_sha_verified": len(actual),
            "no_exact_overlap_with_previous_430_images": True,
            "no_internal_exact_duplicates": True,
            "input_package_files": len(inputs) + 1,
            "package_has_only_images_and_four_identity_fields": True,
            "manifest_sha256": sha((data / "manifest.json").read_bytes()),
            "package_sha256": sha(package.read_bytes()),
            "near_duplicate_or_external_pretraining_audit": "not_run",
        },
    )


def audit_results(package, references, classes):
    with tarfile.open(package) as archive:
        members = {m.name: m for m in archive.getmembers() if m.isfile()}
        runs = sorted(
            name.removesuffix("/summary.json") for name in members if name.endswith("/summary.json")
        )
        output = {}
        for run in runs:

            def read(name, run_name=run):
                return archive.extractfile(members[run_name + "/" + name]).read()

            summary, plan = [json.loads(read(name)) for name in ("summary.json", "plan.json")]
            attempts = [json.loads(line) for line in read("attempts.jsonl").splitlines()]
            predictions = [json.loads(line) for line in read("predictions.jsonl").splitlines()]
            assert len(attempts) == len(references) == summary["images"]
            observed = {row["image_id"]: row for row in attempts}
            assert len(observed) == len(attempts) and set(observed) == set(references)
            for row in attempts:
                assert row["pixel_sha256"] == references[row["image_id"]]["pixel_sha256"]
                assert row["status"] in {"ok", "failed"}
                assert np.isfinite(row["latency_s"]) and row["latency_s"] >= 0
            assert sum(row["status"] == "failed" for row in attempts) == summary["failed_images"]
            assert len(predictions) == summary["predictions"]
            assert all(observed[row["image_id"]]["status"] == "ok" for row in predictions)
            assert all(
                row["parent_association"] == ("parent_bbox_xyxy" in row) for row in predictions
            )
            result = score(references, sorted(references), predictions, classes, 0.1)
            associated = score_parents(references, predictions)
            negative_cases = []
            for image in references.values():
                for category in image["explicit_negative"]:
                    selected = [
                        row
                        for row in predictions
                        if row["image_id"] == image["image_id"]
                        and row["category"] == category
                        and row["confidence"] >= 0.1
                    ]
                    negative_cases.append(
                        {
                            "image_id": image["image_id"],
                            "category": category,
                            "status": observed[image["image_id"]]["status"],
                            "alarm": bool(selected),
                        }
                    )
            output[run] = {
                "summary": summary,
                "plan": plan,
                "independent_point_score": result,
                "independent_with_predicted_parent": associated,
                "negative_queries": len(negative_cases),
                "negative_false_alarms": sum(row["alarm"] for row in negative_cases),
                "negative_failed_queries": sum(row["status"] == "failed" for row in negative_cases),
                "negative_correct_rejections": sum(
                    row["status"] == "ok" and not row["alarm"] for row in negative_cases
                ),
                "attempts_total_latency_s": sum(row["latency_s"] for row in attempts),
                "input_sha256": {
                    name: sha(read(name))
                    for name in ("plan.json", "summary.json", "predictions.jsonl", "attempts.jsonl")
                },
            }
    return {"package_sha256": sha(package.read_bytes()), "models": output}


def score_parents(references, predictions):
    grouped = defaultdict(list)
    for index, row in enumerate(predictions):
        if row["confidence"] >= 0.1 and "parent_bbox_xyxy" in row:
            grouped[row["image_id"], row["category"]].append((index, row))
    dispositions, hits = [], []
    counts = Counter()
    category_hits = Counter()
    for (image_id, category), rows in sorted(grouped.items()):
        image = references[image_id]
        parts = [p for p in image["decoded_parts"] if p["category"] == category]
        matched = set()
        for index, row in sorted(rows, key=lambda pair: -pair[1]["confidence"]):
            x, y = [math.floor(v) for v in row["point_xy"]]
            candidates = []
            if not (0 <= x < image["shape"][1] and 0 <= y < image["shape"][0]):
                disposition = "out_of_bounds"
            else:
                box = row["parent_bbox_xyxy"]
                assert len(box) == 4 and all(math.isfinite(v) for v in box)
                assert box[2] > box[0] and box[3] > box[1]
                for part in parts:
                    a, b, w, h = part["parent"]["bbox"]
                    overlap = max(0, min(box[2], a + w) - max(box[0], a)) * max(
                        0, min(box[3], b + h) - max(box[1], b)
                    )
                    union = w * h + (box[2] - box[0]) * (box[3] - box[1]) - overlap
                    if part["intersection"][y, x] and union > 0 and overlap / union >= 0.5:
                        candidates.append(part["annotation"]["id"])
                if len(candidates) > 1:
                    disposition = "ambiguous"
                elif candidates and candidates[0] not in matched:
                    disposition = "hit"
                    matched.add(candidates[0])
                    hits.append(candidates[0])
                    category_hits[category] += 1
                elif candidates:
                    disposition = "duplicate"
                elif category in image["explicit_negative"] or (
                    parts and category not in image["nonexhaustive"]
                ):
                    disposition = "false_positive"
                else:
                    disposition = "annotation_unknown"
            counts[disposition] += 1
            dispositions.append(
                {
                    "prediction_index": index,
                    "image_id": image_id,
                    "category": category,
                    "disposition": disposition,
                    "part_annotation_id": candidates[0] if disposition == "hit" else None,
                }
            )
    return {
        "hits": len(hits),
        "hit_annotation_ids": sorted(hits),
        "annotated_parts": sum(len(row["parts"]) for row in references.values()),
        "hits_by_category": dict(category_hits),
        "counts": dict(counts),
        "dispositions": dispositions,
        "parent_confidence_threshold": "none beyond inference export; part confidence >=0.1",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path("runs/A_part_preview_deps_20261209").absolute()))
    from pycocotools import mask as mask_utils

    manifest, references, receipt = audit_dataset(
        args.data,
        Path("runs/B_paco_parts_20261209_v2/manifest.json"),
        Path("data/parts/paco_lvis_v1.zip"),
        mask_utils,
    )
    result = {"data": receipt, "new_model_gpu_simulation_calls": 0}
    if args.results:
        result["results"] = audit_results(args.results, references, manifest["classes"])
    result["source_sha256"] = sha(Path(__file__).read_bytes())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
