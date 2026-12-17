import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from reliability_score import score_frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = {
        r["frame_id"]: r
        for r in [json.loads(line) for line in args.manifest.read_text().splitlines()]
    }
    scored = []
    image_entries = []
    for line in args.predictions.read_text().splitlines():
        pred = json.loads(line)
        row = rows[pred["frame_id"]]
        truth = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        detail = score_frame(row, truth, pred["detections"], args.threshold)
        misses = [d for d in detail if not d["hit"]]
        for d in detail:
            if d["anchor_xy"] is not None:
                x, y = d["anchor_xy"]
                actual = int(truth[y, x])
                d["actual_mask_id_at_anchor"] = actual
                actual_category = next(
                    (i["category"] for i in row["instances"] if i["mask_id"] == actual), None
                )
                d["failure_kind"] = (
                    "correct"
                    if d["hit"]
                    else "same_class_wrong_instance"
                    if actual_category == d["category"]
                    else "other_object"
                    if actual_category
                    else "background_or_robot"
                )
            else:
                d["failure_kind"] = "refusal"
            d["pixel_sha256"] = row["pixel_sha256"]
        scored.extend(detail)
        if misses:
            image_entries.append((row, detail, pred["detections"]))
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "details.json").write_text(json.dumps(scored, indent=2))
    report = dict(
        queries=len(scored),
        hits=sum(d["hit"] for d in scored),
        failures=dict(Counter(d["failure_kind"] for d in scored)),
        threshold=args.threshold,
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))
    entries = image_entries[:12]
    preview = Image.new("RGB", (960, max(1, len(entries)) * 330))
    draw = ImageDraw.Draw(preview)
    for index, (row, detail, _detections) in enumerate(entries):
        original = Image.open(args.data / row["image"]).convert("RGB")
        overlay = original.copy()
        painter = ImageDraw.Draw(overlay)
        for d in detail:
            if d["hit"]:
                continue
            item = next(i for i in row["instances"] if i["target"] == d["target"])
            box = item["bbox_xyxy"]
            painter.rectangle(box, outline="lime", width=3)
            if d["anchor_xy"] is not None:
                x, y = d["anchor_xy"]
                painter.ellipse((x - 5, y - 5, x + 5, y + 5), fill="red")
            painter.text((box[0], box[1]), f"GT {d['target']}", fill="lime")
        for column, im in enumerate([original, overlay]):
            im.thumbnail((320, 320))
            preview.paste(im, (column * 320, index * 330 + 10))
        draw.text((640, index * 330 + 10), row["frame_id"], fill="white")
        for offset, d in enumerate(d for d in detail if not d["hit"]):
            draw.text(
                (640, index * 330 + 30 + offset * 30),
                f"{d['target']}: {d['failure_kind']}",
                fill="white",
            )
    preview.save(args.out / "failures.png")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
