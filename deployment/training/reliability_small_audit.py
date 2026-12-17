import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np


def geometry(mask):
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return dict(pixels=0)
    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    best = max(contours, key=cv2.contourArea).reshape(-1, 2)
    polygon = np.zeros(mask.shape, np.uint8)
    if len(best) >= 3:
        cv2.fillPoly(polygon, [best], 1)
    down = cv2.resize(polygon, (mask.shape[1] // 4, mask.shape[0] // 4))
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    return dict(
        pixels=int(mask.sum()),
        width=int(xs.max() - xs.min() + 1),
        height=int(ys.max() - ys.min() + 1),
        touches_border=bool(
            xs.min() == 0
            or ys.min() == 0
            or xs.max() == mask.shape[1] - 1
            or ys.max() == mask.shape[0] - 1
        ),
        components=n - 1,
        largest_component_pixels=int(stats[1:, cv2.CC_STAT_AREA].max()),
        exported_polygon_vertices=len(best),
        polygon_trainable=len(best) >= 3,
        polygon_pixels=int(polygon.sum()),
        downsampled_polygon_pixels=int(down.sum()),
    )


def area_bin(pixels):
    for upper in (4, 16, 64, 256, 1024):
        if pixels < upper:
            return f"lt{upper}"
    return "ge1024"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--predictions", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(s) for s in (args.data / "manifest.jsonl").read_text().splitlines()]
    scored = {}
    if args.predictions:
        from reliability_score import score_frame

        predictions = {
            r["frame_id"]: r for r in map(json.loads, args.predictions.read_text().splitlines())
        }
    else:
        predictions = {}
    output = []
    for row in rows:
        truth = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        if row["frame_id"] in predictions:
            pred = predictions[row["frame_id"]]
            if pred["image_sha256"] != row["image_sha256"]:
                raise ValueError("Prediction/image mismatch")
            scored = {d["target"]: d for d in score_frame(row, truth, pred["detections"], 0.05)}
        else:
            scored = {}
        for instance in row["instances"]:
            if not instance["visible_pixels"]:
                continue
            g = geometry(truth == instance["mask_id"])
            if g["pixels"] != instance["visible_pixels"]:
                raise ValueError("Area mismatch")
            output.append(
                dict(
                    frame_id=row["frame_id"],
                    split=row["split"],
                    camera=row["camera"],
                    target=instance["target"],
                    area_bin=area_bin(g["pixels"]),
                    **g,
                    hit=scored.get(instance["target"], {}).get("hit"),
                )
            )
    grouped = defaultdict(list)
    for item in output:
        grouped[(item["split"], item["camera"], item["area_bin"])].append(item)
    summary = []
    for (split, camera, size), values in sorted(grouped.items()):
        measured = [v for v in values if v["hit"] is not None]
        summary.append(
            dict(
                split=split,
                camera=camera,
                area_bin=size,
                queries=len(values),
                border=sum(v["touches_border"] for v in values),
                missing_polygon=sum(not v["polygon_trainable"] for v in values),
                erased_at_stride4=sum(
                    v["polygon_trainable"] and not v["downsampled_polygon_pixels"] for v in values
                ),
                scored=len(measured),
                hits=sum(v["hit"] for v in measured),
            )
        )
    report = dict(
        manifest_sha256=hashlib.sha256((args.data / "manifest.jsonl").read_bytes()).hexdigest(),
        frames=dict(Counter(r["split"] for r in rows)),
        groups=summary,
        limitation=(
            "Stride4 raster audit approximates polygon supervision; "
            "not proof of actual augmented loader targets. All visible queries retained."
        ),
    )
    (args.out / "geometry.jsonl").write_text("".join(json.dumps(r) + "\n" for r in output))
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
