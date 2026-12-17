import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(path):
    return [json.loads(row) for row in path.read_text(encoding="utf-8-sig").splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_references(images, mask_utils):
    references = {}
    for image in images:
        parts = []
        shape = (image["source_image"]["height"], image["source_image"]["width"])
        for part in image["parts"]:
            decoded = []
            for record in (part["annotation"], part["parent"]):
                segmentation = record["segmentation"]
                if isinstance(segmentation, list):
                    segmentation = mask_utils.merge(mask_utils.frPyObjects(segmentation, *shape))
                elif isinstance(segmentation["counts"], list):
                    segmentation = mask_utils.frPyObjects(segmentation, *shape)
                mask = mask_utils.decode(segmentation).astype(bool)
                assert mask.shape == shape
                decoded.append(mask)
            parts.append({**part, "intersection": decoded[0] & decoded[1]})
        references[image["image_id"]] = {**image, "decoded_parts": parts, "shape": shape}
    return references


def score(references, image_ids, predictions, classes, threshold, *, centers=False):
    grouped = defaultdict(list)
    for index, prediction in enumerate(predictions):
        assert prediction["image_id"] in image_ids
        assert prediction["category"] in classes
        assert 0 <= prediction["confidence"] <= 1
        assert prediction["pixel_sha256"] == references[prediction["image_id"]]["pixel_sha256"]
        if prediction["confidence"] >= threshold:
            grouped[prediction["image_id"], prediction["category"]].append((index, prediction))
    categories = {}
    hits, dispositions = {}, []
    for category in classes:
        counts = Counter()
        for image_id in image_ids:
            image = references[image_id]
            parts = [part for part in image["decoded_parts"] if part["category"] == category]
            counts["annotated_parts"] += len(parts)
            found = set()
            queried = grouped[image_id, category]
            if parts:
                counts["positive_image_category_queries"] += 1
                counts["positive_image_category_no_result"] += not queried
            for index, prediction in sorted(queried, key=lambda row: -row[1]["confidence"]):
                point = prediction["point_xy"]
                if centers:
                    box = prediction["bbox_xyxy"]
                    point = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
                assert all(math.isfinite(value) for value in point)
                x, y = [math.floor(value) for value in point]
                candidates = []
                if 0 <= y < image["shape"][0] and 0 <= x < image["shape"][1]:
                    candidates = [i for i, part in enumerate(parts) if part["intersection"][y, x]]
                    if len(candidates) > 1:
                        disposition = "ambiguous"
                    elif candidates and candidates[0] not in found:
                        found.add(candidates[0])
                        disposition = "hit"
                    elif candidates:
                        disposition = "duplicate"
                    elif category in image["explicit_negative"] or (
                        parts and category not in image["nonexhaustive"]
                    ):
                        disposition = "false_positive"
                    else:
                        disposition = "annotation_unknown"
                else:
                    disposition = "out_of_bounds"
                counts[disposition] += 1
                annotation_id = (
                    parts[candidates[0]]["annotation"]["id"] if disposition == "hit" else None
                )
                if annotation_id is not None:
                    hits[annotation_id] = {"image_id": image_id, "category": category}
                dispositions.append(
                    {
                        "prediction_index": index,
                        "image_id": image_id,
                        "category": category,
                        "disposition": disposition,
                        "part_annotation_id": annotation_id,
                    }
                )
        categories[category] = dict(counts)
    total = sum((Counter(counts) for counts in categories.values()), Counter())
    tp, annotated = total["hit"], total["annotated_parts"]
    fp = sum(total[key] for key in ("false_positive", "duplicate", "out_of_bounds"))
    fn = annotated - tp
    return {
        "threshold": threshold,
        "annotated_parts": annotated,
        "hits": tp,
        "misses": fn,
        "known_false_positives": fp,
        "point_recall": tp / annotated if annotated else None,
        "adjudicable_precision": tp / (tp + fp) if tp + fp else None,
        "adjudicable_f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
        "by_category": categories,
        "counts": dict(total),
        "hit_annotation_ids": sorted(hits),
        "dispositions": dispositions,
    }


def audit_model(run, references, classes, expected_ids, scores):
    plan, partition, result = [
        load(run / name) for name in ("plan.json", "partition.json", "result.json")
    ]
    assert partition["calibration_image_ids"] == expected_ids[::2]
    assert partition["test_image_ids"] == expected_ids[1::2]
    with (run / "training/results.csv").open(encoding="utf-8") as handle:
        epochs = [
            {key.strip(): value for key, value in row.items()} for row in csv.DictReader(handle)
        ]
    assert [int(row["epoch"]) for row in epochs] == list(range(1, plan["epochs"] + 1))
    assert all(math.isfinite(float(value)) for row in epochs for value in row.values())
    assert sha(run.parent / "part_train.py") == plan["script_sha256"]
    assert plan["checkpoint"] == "fixed_final_epoch_last.pt"
    assert result["checkpoint_file"] == "training/weights/last.pt"
    reports, predictions, attempts = {}, {}, {}
    for split, key in (("calibration", "calibration_image_ids"), ("test", "test_image_ids")):
        attempts[split] = lines(run / split / "attempts.jsonl")
        predictions[split] = lines(run / split / "predictions.jsonl")
        assert [row["image_id"] for row in attempts[split]] == partition[key]
        assert len({row["image_id"] for row in attempts[split]}) == len(partition[key])
        for attempt in attempts[split]:
            assert attempt["status"] == "ok"
            assert attempt["pixel_sha256"] == references[attempt["image_id"]]["pixel_sha256"]
            assert attempt["latency_s"] >= 0
        assert len(predictions[split]) == result["predictions"][split]["predictions"]
        assert math.isclose(
            sum(row["latency_s"] for row in attempts[split]),
            result["predictions"][split]["inference_total_s"],
            abs_tol=1e-8,
        )
    calibration = [
        score(
            references, partition["calibration_image_ids"], predictions["calibration"], classes, t
        )
        for t in plan["threshold_grid"]
    ]
    choice = max(
        calibration, key=lambda row: (row["adjudicable_f1"], row["point_recall"], row["threshold"])
    )
    selection = load(scores / "selection.json")
    assert choice["threshold"] == selection["chosen"]["threshold"]
    for actual, official in zip(calibration, selection["candidates"], strict=True):
        assert actual["threshold"] == official["threshold"]
        assert math.isclose(actual["adjudicable_f1"], official["f1_adjudicable"], abs_tol=1e-12)
    test = score(
        references, partition["test_image_ids"], predictions["test"], classes, choice["threshold"]
    )
    official = load(scores / "test_report.json")
    for key in ("annotated_parts", "hits", "misses", "known_false_positives", "point_recall"):
        assert test[key] == official["overall"][key]
    official_dispositions = sorted(
        (case["image_id"], case["category"], pred["disposition"], pred["part_annotation_id"])
        for case in official["cases"]
        for pred in case["detections"]
    )
    actual_dispositions = sorted(
        (row["image_id"], row["category"], row["disposition"], row["part_annotation_id"])
        for row in test["dispositions"]
    )
    assert actual_dispositions == official_dispositions
    centers = score(
        references,
        partition["test_image_ids"],
        predictions["test"],
        classes,
        choice["threshold"],
        centers=True,
    )
    for split in ("calibration", "test"):
        reports[split] = {
            "attempts": len(attempts[split]),
            "predictions": len(predictions[split]),
            "inference_total_s": sum(row["latency_s"] for row in attempts[split]),
            "p50_s": float(np.percentile([row["latency_s"] for row in attempts[split]], 50)),
            "p95_s": float(np.percentile([row["latency_s"] for row in attempts[split]], 95)),
        }
    return {
        "run": str(run),
        "training_epochs": len(epochs),
        "training_s": result["training_s"],
        "selected_threshold": choice["threshold"],
        "calibration_candidates": [
            {
                key: value
                for key, value in row.items()
                if key not in {"dispositions", "hit_annotation_ids", "by_category", "counts"}
            }
            for row in calibration
        ],
        "test": test,
        "same_detections_using_bbox_centers": centers,
        "attempt_summary": reports,
        "source_sha256": plan["script_sha256"],
        "initial_weights_sha256_recorded": plan["weights_sha256"],
        "final_checkpoint_sha256_recorded": result["checkpoint_sha256"],
        "checkpoint_bytes_available_locally": (run / result["checkpoint_file"]).is_file(),
        "input_sha256": {
            name: sha(run / name)
            for name in (
                "plan.json",
                "partition.json",
                "result.json",
                "training/results.csv",
                "calibration/predictions.jsonl",
                "calibration/attempts.jsonl",
                "test/predictions.jsonl",
                "test/attempts.jsonl",
            )
        },
    }


def compare_hits(left, right, parts):
    a, b = set(left["hit_annotation_ids"]), set(right["hit_annotation_ids"])
    output = {}
    for category in {row["category"] for row in parts} | {"all"}:
        scope = {
            row["annotation"]["id"]
            for row in parts
            if category == "all" or row["category"] == category
        }
        output[category] = {
            "annotations": len(scope),
            "both_hit": len(a & b & scope),
            "right_only_hit": sorted((b - a) & scope),
            "left_only_hit": sorted((a - b) & scope),
            "both_miss": len(scope - a - b),
        }
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.mask_dependencies.absolute()))
    from pycocotools import mask as mask_utils

    manifest = load(args.manifest)
    images = [row for row in manifest["images"] if row["split"] == "val" and row["status"] == "ok"]
    references = make_references(images, mask_utils)
    ordered = sorted(
        references, key=lambda i: hashlib.sha256(f"rua.part.holdout.v1/{i}".encode()).digest()
    )
    pixel_receipts = []
    for image in [row for row in manifest["images"] if row["status"] == "ok"]:
        path = args.manifest.parent / image["file"]
        assert sha(path) == image["sha256"]
        with Image.open(path) as opened:
            pixels = np.asarray(opened.convert("RGB"))
        assert hashlib.sha256(pixels.tobytes()).hexdigest() == image["pixel_sha256"]
        pixel_receipts.append(image["image_id"])
    reports = {
        name: audit_model(
            args.base / "final_received" / (name + "40_r2"),
            references,
            manifest["classes"],
            ordered,
            args.base / (name + "_scores"),
        )
        for name in ("bbox", "seg")
    }
    parts = [part for image_id in ordered[1::2] for part in references[image_id]["parts"]]
    result = {
        "models": reports,
        "verified_local_image_files": len(pixel_receipts),
        "manifest_sha256": sha(args.manifest),
        "bbox_to_seg_annotation_pairing": compare_hits(
            reports["bbox"]["test"], reports["seg"]["test"], parts
        ),
        "seg_center_to_recorded_point_pairing": compare_hits(
            reports["seg"]["same_detections_using_bbox_centers"], reports["seg"]["test"], parts
        ),
        "limits": [
            "Both models/thresholds evaluated on same holdout, not independent samples",
            "Initialization/supervision differ; model delta does not isolate point strategy",
            "Seg center comparison is post-hoc at frozen threshold, not threshold selection",
            "Predicted masks absent; max-distance point cannot be independently reconstructed",
            "No predicted parent boxes; mask-intersection score does not test parent association",
            "Checkpoint SHA recorded only; local weight bytes unavailable for verification",
            "No language model or robot actions; no task speedup or deployment acceptance inferred",
        ],
        "B_new_inference_or_training_calls": 0,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(
        json.dumps(
            {
                "out": str(args.out),
                "test_hits": {name: row["test"]["hits"] for name, row in reports.items()},
                "seg_bbox_center_hits": reports["seg"]["same_detections_using_bbox_centers"][
                    "hits"
                ],
            }
        )
    )


if __name__ == "__main__":
    main()
