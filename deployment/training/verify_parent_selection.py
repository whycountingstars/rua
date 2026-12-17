import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
from deployment.local_rua.evaluation.part_metrics import _box_iou, decode_mask  # noqa: E402
from deployment.training.clean_predicted_crop_negatives import negative_conflicts_with_visible_part  # noqa: E402


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    references = json.loads(
        (ROOT / "runs/A_parent_selection_20261209_v1/manifest.json").read_bytes()
    )["images"]
    expected = {row["image_id"]: row["pixel_sha256"] for row in references}
    reports = {}
    for folder in (
        "A_parent_resolution_20261209_v1",
        "A_parent_model_m_20261209_v1",
        "A_parent_model_x_20261209_v1",
    ):
        path = ROOT / "runs" / folder
        plan = json.loads((path / "plan.json").read_bytes())
        assert sha(path / "source.py") == plan["source_sha256"]
        selection = json.loads((path / "selection.json").read_bytes())
        for variant in selection["variants"]:
            run = path / variant["name"]
            predictions = [
                json.loads(line)
                for line in (run / "parent_detections.jsonl").read_bytes().splitlines()
            ]
            attempts = [
                json.loads(line) for line in (run / "attempts.jsonl").read_bytes().splitlines()
            ]
            assert len(attempts) == len(expected) and len({r["image_id"] for r in attempts}) == len(
                expected
            )
            assert all(
                r["status"] == "ok" and r["pixel_sha256"] == expected[r["image_id"]]
                for r in attempts
            )
            counts, total = Counter(), Counter()
            for row in references:
                current = [
                    p
                    for p in predictions
                    if p["image_id"] == row["image_id"] and p["confidence"] >= 0.1
                ]
                for part in row["parts"]:
                    category = part["category"]
                    total[category] += 1
                    counts[category] += int(
                        any(
                            p["category"] == category.split(":")[0]
                            and _box_iou(p["bbox_xyxy"], part["parent"]["bbox"]) >= 0.5
                            for p in current
                        )
                    )
            for category in total:
                assert counts[category] == variant["by_category"][category]["hits"]
                assert total[category] == variant["by_category"][category]["parts"]
            reports[f"{folder}/{variant['name']}"] = dict(
                hits=sum(counts.values()), parts=sum(total.values())
            )
    source = ROOT / "runs/B_part_expanded_20261209_v1/manifest.json"
    original = {r["image_id"]: r for r in json.loads(source.read_bytes())["images"]}
    clean = ROOT / "runs/A_part_m_crops_clean_20261209_v1"
    records = [json.loads(line) for line in (clean / "samples.jsonl").read_bytes().splitlines()]
    groups = {False: [], True: []}
    masks = {}
    for row in records:
        key = (row["image_id"], row["category"])
        parent = original[row["image_id"]]
        if not row["label"]:
            if key not in masks:
                shape = (parent["source_image"]["height"], parent["source_image"]["width"])
                mask = np.zeros(shape, np.uint8)
                for part in parent["parts"]:
                    if part["category"] == row["category"]:
                        mask |= decode_mask(part["annotation"]["segmentation"], shape)
                masks[key] = mask
            assert not negative_conflicts_with_visible_part(row["parent_bbox_xyxy"], masks[key])
        group = int(hashlib.sha256(str(row["image_id"]).encode()).hexdigest()[:8], 16) % 10 == 0
        groups[group].append(row)
    ids = [{r["image_id"] for r in groups[key]} for key in (False, True)]
    assert not ids[0].intersection(ids[1])
    array_sha = {}
    for group, name in ((False, "train"), (True, "selection")):
        data = np.load(clean / f"{name}.npz")
        assert data["present"].tolist() == [r["label"] for r in groups[group]]
        assert (data["masks"][data["present"] == 0] == 0).all()
        array_sha[name] = sha(clean / f"{name}.npz")
    result = dict(
        eight_parent_variants_recomputed=reports,
        clean_samples=len(records),
        clean_negative_checks=sum(not r["label"] for r in records),
        train_selection_image_overlap=0,
        arrays_sha256=array_sha,
        training_samples_source_sha256=sha(clean / "samples.jsonl"),
    )
    (ROOT / "runs/A_parent_candidates_20261209_v1/verification.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
