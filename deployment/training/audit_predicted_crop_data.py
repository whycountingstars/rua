import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_part_predicted_crops_20261209_v1"
manifest = json.loads((ROOT / "runs/B_part_expanded_20261209_v1/manifest.json").read_bytes())
images = {row["image_id"]: row for row in manifest["images"]}
records = [json.loads(line) for line in (OUT / "samples.jsonl").read_bytes().splitlines()]
counts, split_ids, split_counts = Counter(), {False: set(), True: set()}, Counter()
decoder_differences = set()
for row in records:
    original = images[row["image_id"]]
    category = row["category"]
    label = row["label"]
    if row["actual_decoded_pixel_sha256"] != original["pixel_sha256"]:
        decoder_differences.add(row["image_id"])
    by_id = {p["annotation"]["id"]: p for p in original["parts"] if p["category"] == category}
    if label:
        assert row["matched_ids"] and set(row["matched_ids"]) <= set(by_id)
    else:
        assert not row["matched_ids"]
        assert category in original["explicit_negative"] or (
            by_id and category not in original["nonexhaustive"]
        )
    group = int(hashlib.sha256(str(row["image_id"]).encode()).hexdigest()[:8], 16) % 10 == 0
    split_ids[group].add(row["image_id"])
    split_counts[group] += 1
    counts[f"{category}/{label}"] += 1
assert not split_ids[False].intersection(split_ids[True])
for group, name in ((False, "train"), (True, "selection")):
    data = np.load(OUT / f"{name}.npz")
    assert len(data["present"]) == split_counts[group]
    selected_records = [
        r
        for r in records
        if (int(hashlib.sha256(str(r["image_id"]).encode()).hexdigest()[:8], 16) % 10 == 0) == group
    ]
    assert data["present"].tolist() == [r["label"] for r in selected_records]
    assert data["rgb"].shape == (split_counts[group], 256, 256, 3)
    assert data["masks"].shape == (split_counts[group], 256, 256)
    assert (data["masks"][data["present"] == 0] == 0).all()
    assert (data["masks"][data["present"] == 1].max(axis=(1, 2)) > 0).all()
artifacts = {}
for file in ("train.npz", "selection.npz", "samples.jsonl", "plan.json", "source.py"):
    with (OUT / file).open("rb") as handle:
        artifacts[file] = hashlib.file_digest(handle, "sha256").hexdigest()
result = dict(
    records=len(records),
    counts=counts,
    train_images=len(split_ids[False]),
    selection_images=len(split_ids[True]),
    split_image_overlap=0,
    array_order_and_negative_zero_masks_verified=True,
    artifact_sha256=artifacts,
    jpeg_decoder_difference_images=len(decoder_differences),
    decoder_note="training uses recorded actual comfyenv RGB; prior manifest used project Pillow",
    limits=(
        "checks annotation membership, split and arrays; "
        "does not prove annotations complete or semantically correct"
    ),
)
(OUT / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result))
