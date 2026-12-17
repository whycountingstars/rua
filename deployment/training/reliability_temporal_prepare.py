import argparse
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "images").mkdir()
    (args.out / "truth").mkdir()
    plan = json.loads(args.plan.read_text())
    original = [
        json.loads(line) for line in (args.source / "manifest.jsonl").read_text().splitlines()
    ]
    rows = []
    for sample in original:
        frame = Path(sample["input"]["image"]).stem
        rgb = args.source / sample["input"]["image"]
        pixels = np.asarray(Image.open(rgb).convert("RGB"))
        assert hashlib.sha256(pixels.tobytes()).hexdigest() == sample["input"]["pixel_sha256"]
        label = json.loads((args.source / sample["annotation"]).read_text())
        mask = np.load(args.source / label["mask"], allow_pickle=False)["mask"]
        assert int(mask.sum()) == label["visible_pixels"]
        target = label["target_id"]
        category = target.rsplit("_", 1)[0]
        assert category in plan["classes"]
        height, width = pixels.shape[:2]
        image_path = "images/" + frame + ".png"
        (args.out / image_path).write_bytes(rgb.read_bytes())
        mask_path = "truth/" + frame + ".npz"
        np.savez_compressed(args.out / mask_path, instance_map=mask.astype(np.uint16))
        ys, xs = np.nonzero(mask)
        bbox = (
            None
            if not len(xs)
            else [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]
        )
        rows.append(
            dict(
                frame_id=frame,
                image=image_path,
                image_sha256=hashlib.sha256(rgb.read_bytes()).hexdigest(),
                pixel_sha256=sample["input"]["pixel_sha256"],
                width=width,
                height=height,
                mask=mask_path,
                split="dynamic_challenge",
                split_group=sample["split_group"],
                camera=sample["input"]["camera"],
                control_step=label.get("truth_control_step"),
                temporal_truth=label.get("temporal", {}),
                instances=[
                    dict(
                        target=target,
                        category=category,
                        class_id=plan["classes"].index(category),
                        mask_id=1,
                        visible_pixels=label["visible_pixels"],
                        bbox_xyxy=bbox,
                    )
                ],
            )
        )
    (args.out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (args.out / "plan.json").write_bytes(args.plan.read_bytes())
    challenge = dict(
        status="frozen_before_any_selected_model_dynamic_inference",
        frames=len(rows),
        source=str(args.source),
        source_manifest_sha256=hashlib.sha256(
            (args.source / "manifest.jsonl").read_bytes()
        ).hexdigest(),
        scope=(
            "All captured frames from one prior truth-guided heldout task3 trajectory; "
            "no new policy success claim"
        ),
        invisible_targets="Count false-visible separately; no absent-state claim if occluded",
        visible_queries=sum(i["visible_pixels"] > 0 for r in rows for i in r["instances"]),
        state_counts=dict(Counter(r["temporal_truth"].get("state", "unlabelled") for r in rows)),
        model_threshold_frozen_from_static_validation=True,
        training_or_threshold_tuning_allowed=False,
    )
    (args.out / "challenge.json").write_text(json.dumps(challenge, indent=2))
    files = [p for p in args.out.rglob("*") if p.is_file()]
    payload = args.out / "payload.tar.gz"
    with tarfile.open(payload, "w:gz") as archive:
        for p in files:
            archive.add(p, arcname=p.relative_to(args.out))
    integrity = dict(
        size=payload.stat().st_size, sha256=hashlib.sha256(payload.read_bytes()).hexdigest()
    )
    (args.out / "payload.json").write_text(json.dumps(integrity, indent=2))
    print(json.dumps(dict(**challenge, payload=integrity)))


if __name__ == "__main__":
    main()
