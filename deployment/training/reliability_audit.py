import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = [
        json.loads(line) for line in (args.prepared / "manifest.jsonl").read_text().splitlines()
    ]
    groups = defaultdict(list)
    for row in rows:
        groups[row["split"]].append(row)
    report = {}
    images = {}
    for split, items in groups.items():
        report[split] = dict(
            frames=len(items),
            unique_pixels=len({r["pixel_sha256"] for r in items}),
            unique_scene_signatures=len({r["scene_signature"] for r in items}),
            bddl_groups=len({r["split_group"] for r in items}),
            visible_queries=sum(bool(i["visible_pixels"]) for r in items for i in r["instances"]),
            visible_under_16_pixels=sum(
                0 < i["visible_pixels"] < 16 for r in items for i in r["instances"]
            ),
        )
        features = []
        for row in items:
            rgb = np.asarray(Image.open(args.data / row["image"]).convert("RGB"))
            small = cv2.resize(rgb, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            features.append(small.reshape(-1))
            images[row["frame_id"]] = rgb
        groups[split] = (items, np.stack(features))
    nearest = []
    training, train_features = groups["train"]
    for split in ["validation", "test"]:
        items, features = groups[split]
        squared = (
            (features**2).sum(1)[:, None]
            + (train_features**2).sum(1)[None, :]
            - 2 * features @ train_features.T
        )
        squared = np.maximum(squared, 0) / train_features.shape[1]
        for row, distances in zip(items, squared, strict=True):
            idx = int(distances.argmin())
            nearest.append(
                dict(
                    split=split,
                    frame_id=row["frame_id"],
                    nearest_train=training[idx]["frame_id"],
                    thumbnail_rgb_rmse=float(np.sqrt(distances[idx])),
                    same_scene_signature=row["scene_signature"] == training[idx]["scene_signature"],
                )
            )
    nearest.sort(key=lambda r: r["thumbnail_rgb_rmse"])
    args.out.mkdir(exist_ok=True, parents=True)
    report["nearest_thumbnail_pairs"] = nearest
    report["thumbnail_distance_is_not_independence_proof"] = True
    report["manifest_sha256"] = hashlib.sha256(
        (args.prepared / "manifest.jsonl").read_bytes()
    ).hexdigest()
    (args.out / "scene_audit.json").write_text(json.dumps(report, indent=2))
    preview = Image.new("RGB", (960, 4 * 340))
    draw = ImageDraw.Draw(preview)
    for i, pair in enumerate(nearest[:4]):
        for col, key in enumerate(["frame_id", "nearest_train"]):
            im = Image.fromarray(images[pair[key]])
            im.thumbnail((320, 320))
            preview.paste(im, (col * 320, i * 340 + 20))
            draw.text((col * 320, i * 340), pair[key], fill="white")
        diff = np.abs(
            images[pair["frame_id"]].astype(float) - images[pair["nearest_train"]].astype(float)
        )
        diff = np.clip(diff * 3, 0, 255).astype(np.uint8)
        im = Image.fromarray(diff)
        im.thumbnail((320, 320))
        preview.paste(im, (640, i * 340 + 20))
        draw.text(
            (640, i * 340), f"RMSE {pair['thumbnail_rgb_rmse']:.4f}; RGB diff x3", fill="white"
        )
    preview.save(args.out / "closest_train_holdout.png")
    print(json.dumps({k: v for k, v in report.items() if k not in ["nearest_thumbnail_pairs"]}))


if __name__ == "__main__":
    main()
