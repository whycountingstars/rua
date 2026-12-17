import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import pixel_hash, read_jsonl, validate_groups  # noqa: E402
from evaluate import score_selection  # noqa: E402


def audit(plan_dir):
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    split_rows = {s: read_jsonl(plan_dir / (s + ".jsonl")) for s in ("train", "validation", "test")}
    flat = [row for rows in split_rows.values() for row in rows]
    validate_groups(flat)
    checked_images = set()
    for split, rows in split_rows.items():
        counts = Counter(row["answer"]["visibility"] for row in rows)
        if not {"visible", "absent", "unknown"}.issubset(counts):
            raise ValueError(f"Missing visibility class in {split}")
        if dict(counts) != plan["per_split_visibility"][split]:
            raise ValueError("Plan counts mismatch")
        for row in rows:
            if row["split"] != split or row["message_order"] != plan["message_order"]:
                raise ValueError("Split or layout mismatch")
            image_path = Path(row["image"])
            if image_path.parent.name != "inputs":
                raise ValueError("Only input images may reach model")
            with Image.open(image_path) as image:
                rgb = np.asarray(image.convert("RGB"))
            if rgb.shape[:2] != (plan["image_side"], plan["image_side"]):
                raise ValueError("Unexpected source image resolution")
            if pixel_hash(rgb) != row["pixel_sha256"]:
                raise ValueError("Stale image hash")
            checked_images.add(row["pixel_sha256"])
            source = Path(row["source"])
            label = json.loads((source / row["annotation"]).read_text(encoding="utf-8"))
            mask = np.load(source / label["mask"], allow_pickle=False)["mask"].astype(bool)
            if label["pixel_sha256"] != row["pixel_sha256"] or mask.shape != rgb.shape[:2]:
                raise ValueError("Annotation frame mismatch")
            scored = score_selection(row["answer"], label, mask)
            if not scored["semantic_correct"]:
                raise ValueError("Supervised answer no longer matches instance mask")
    return dict(
        schema="rua.locator.preflight.v1",
        data_checks_passed=True,
        examples={s: len(r) for s, r in split_rows.items()},
        unique_images=len(checked_images),
        visibility=plan["per_split_visibility"],
        image_side=plan["image_side"],
        message_order=plan["message_order"],
        manifests_sha256={
            s: hashlib.sha256((plan_dir / (s + ".jsonl")).read_bytes()).hexdigest()
            for s in split_rows
        },
        model_tokenization_checked=False,
        gpu_memory_checked=False,
        remote_training_started=False,
        execution_ready=False,
        limitations=[
            "Data-level audit, not a GPU/model capability or privacy proof",
            "Only 2 held-out task families and correlated image augmentation",
            "Need processor context budget, gradient/memory and resource handoff",
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.plan)
    with args.out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
