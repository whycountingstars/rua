import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).absolute().parents[2]


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    checked = {}
    previous_pixels = set()
    for file in (
        "runs/B_part_expanded_20261209_v1/manifest.json",
        "runs/B_paco_parts_20261209_v1/manifest.json",
        "runs/B_paco_parts_20261209_v2/manifest.json",
        "runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json",
    ):
        previous_pixels.update(
            row["pixel_sha256"]
            for row in json.loads((ROOT / file).read_bytes())["images"]
            if row.get("pixel_sha256")
        )
    for version, count in ((1, 120), (2, 152)):
        folder = ROOT / f"runs/A_part_official_test_20261209_v{version}"
        manifest = json.loads((folder / "manifest.json").read_bytes())
        pixels = {row["pixel_sha256"] for row in manifest["images"]}
        assert not previous_pixels.intersection(pixels)
        previous_pixels.update(pixels)
        assert len(pixels) == len(manifest["images"])
        assert sum(len(row["parts"]) for row in manifest["images"]) == count
        checked[f"test_v{version}"] = dict(
            manifest_sha256=sha(folder / "manifest.json"), images=len(pixels), parts=count
        )
    for runname, expected_epochs in (
        ("A_part_point_refiner_20261209_v1", 24),
        ("A_part_point_refiner_clean_20261209_v1", 24),
    ):
        folder = ROOT / "runs" / runname
        plan = json.loads((folder / "plan.json").read_bytes())
        assert sha(folder / "source.py") == plan["source_sha256"]
        assert sha(folder / "base_source.py") == plan["base_source_sha256"]
        rows = [json.loads(line) for line in (folder / "epochs.jsonl").read_bytes().splitlines()]
        assert [row["epoch"] for row in rows] == list(range(1, expected_epochs + 1))
        checked[runname] = dict(
            epochs=len(rows),
            training_elapsed_s=rows[-1]["elapsed_s"],
            checkpoint_sha256=sha(folder / "best.pt"),
        )
    clean = ROOT / "runs/A_part_predicted_crops_clean_20261209_v1"
    records = [json.loads(line) for line in (clean / "samples.jsonl").read_bytes().splitlines()]
    by_split = {True: [], False: []}
    for row in records:
        key = int(hashlib.sha256(str(row["image_id"]).encode()).hexdigest()[:8], 16) % 10 == 0
        by_split[key].append(row)
    ids = [{r["image_id"] for r in by_split[key]} for key in (False, True)]
    assert not ids[0].intersection(ids[1])
    hashes = {}
    for group, name in ((False, "train"), (True, "selection")):
        data = np.load(clean / f"{name}.npz")
        assert data["present"].tolist() == [r["label"] for r in by_split[group]]
        assert (data["masks"][data["present"] == 0] == 0).all()
        hashes[name] = sha(clean / f"{name}.npz")
    checked["clean_data"] = dict(
        records=len(records),
        counts=dict(Counter(r["label"] for r in records)),
        image_split_overlap=0,
        arrays_sha256=hashes,
    )
    sys_path = ROOT / "deployment/training"
    import sys

    sys.path[:0] = [str(sys_path), str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
    from score_point_pipeline import score

    score_checks = {}
    run_groups = (
        (
            "A_part_point_refiner_20261209_v1",
            1,
            ("test_base_yolo", "test_point_yolo", "test_official_paco", "test_point_gated"),
        ),
        (
            "A_part_point_refiner_clean_20261209_v1",
            2,
            ("test_v2_previous", "test_v2_clean", "test_v2_gate"),
        ),
    )
    for folder, version, runs in run_groups:
        manifest_path = ROOT / f"runs/A_part_official_test_20261209_v{version}/manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        for name in runs:
            path = ROOT / "runs" / folder / name
            predictions = [
                json.loads(line) for line in (path / "predictions.jsonl").read_bytes().splitlines()
            ]
            attempts = [
                json.loads(line) for line in (path / "attempts.jsonl").read_bytes().splitlines()
            ]
            report = score(manifest, "test", predictions, attempts)
            saved = json.loads((path / "score.json").read_bytes())
            for key in ("point", "with_predicted_parent", "negatives"):
                assert report[key] == saved[key], (name, key)
            for key in ("queries", "hits"):
                assert report["first_point_query"][key] == saved["first_point_query"][key]
            assert saved["sha256"]["manifest"] == sha(manifest_path)
            assert saved["sha256"]["predictions"] == sha(path / "predictions.jsonl")
            assert saved["sha256"]["attempts"] == sha(path / "attempts.jsonl")
            score_checks[name] = dict(
                images=len(attempts),
                failed=sum(row["status"] != "ok" for row in attempts),
                score_sha256=sha(path / "score.json"),
            )
    checked["all_seven_scores_recomputed_and_equal"] = score_checks
    out = ROOT / "runs/A_part_point_refiner_clean_20261209_v1/verification.json"
    out.write_text(json.dumps(checked, indent=2), encoding="utf-8")
    print(json.dumps(checked))


if __name__ == "__main__":
    main()
