import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from dataset import read_jsonl, write_json, write_jsonl
from PIL import Image
from tracking import SparseTargetTracker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--camera", default="agentview")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = [
        r for r in read_jsonl(args.run / "manifest.jsonl") if r["input"]["camera"] == args.camera
    ]
    stride = json.loads((args.run / "config.json").read_text())["stride"]
    manifest = sorted(
        (r for r in manifest if r["input"]["frame_id"] % stride == 0),
        key=lambda r: r["input"]["frame_id"],
    )
    tracker = SparseTargetTracker()
    details, timings = [], []
    for index, row in enumerate(manifest):
        data = row["input"]
        image = np.asarray(Image.open(args.run / data["image"]).convert("RGB"))
        label = json.loads((args.run / row["annotation"]).read_text())
        mask = np.load(args.run / label["mask"], allow_pickle=False)["mask"].astype(bool)
        if index == 0:
            if not mask.any():
                raise ValueError("Oracle-seed replay requires an initially visible target")
            height, width = mask.shape
            x, y = label["anchor_xy_norm"]
            box = [
                v * (width if i % 2 == 0 else height) for i, v in enumerate(label["bbox_xyxy_norm"])
            ]
            result = tracker.initialize(
                image,
                [x * (width - 1), y * (height - 1)],
                box,
                data["simulation_time_s"],
                allowed_mask=mask,
            )
            seed = result
            continue
        result = tracker.update(image, data["simulation_time_s"])
        timings.append(result["wall_s"])
        hit = False
        if result["status"] == "tracked":
            x, y = result["anchor_xy_px"]
            r, c = round(y), round(x)
            if 0 <= r < mask.shape[0] and 0 <= c < mask.shape[1]:
                hit = bool(mask[r, c])
        details.append(
            dict(
                frame_id=data["frame_id"],
                truth_visible=bool(mask.any()),
                anchor_on_target=hit,
                **result,
            )
        )
    args.out.mkdir(parents=True, exist_ok=False)
    write_jsonl(args.out / "frames.jsonl", details)
    tracked = [d for d in details if d["status"] == "tracked"]
    result = dict(
        scope="Oracle mask/point initialization, then RGB-only tracking; no real 4B calls",
        source=str(args.run),
        camera=args.camera,
        seed=seed,
        frames=len(details),
        status_counts=dict(Counter(d["status"] for d in details)),
        tracked_target_hits=sum(d["anchor_on_target"] for d in tracked),
        confident_wrong_track=sum(not d["anchor_on_target"] for d in tracked),
        hit_rate_when_tracked=sum(d["anchor_on_target"] for d in tracked) / len(tracked)
        if tracked
        else None,
        coverage=len(tracked) / len(details) if details else None,
        latency_ms=dict(
            p50=float(np.percentile(timings, 50) * 1000),
            p95=float(np.percentile(timings, 95) * 1000),
        )
        if timings
        else None,
        limitations=[
            "oracle initialization is privileged; not model perception accuracy",
            "mask only initializes/scores, never filters subsequent tracker decisions",
            "high optical-flow consistency can still track background/occluder",
            "no holding/completion claims, no end-to-end token savings",
        ],
    )
    write_json(args.out / "result.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
