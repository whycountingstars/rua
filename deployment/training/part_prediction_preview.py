import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.mask_dependencies.absolute()))
    sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "local_rua/evaluation"))
    from part_metrics import decode_mask

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = json.loads(args.report.read_text(encoding="utf-8"))
    images = {r["image_id"]: r for r in manifest["images"]}
    categories = manifest["classes"]
    args.out.mkdir(parents=True, exist_ok=False)
    chosen = []
    for category in categories:
        cases = [r for r in report["cases"] if r["category"] == category and r["annotated_parts"]]
        hits = [r for r in cases if any(d["disposition"] == "hit" for d in r["detections"])]
        misses = (
            [r for r in cases if r["missed_annotation_ids"]]
            if cases and "missed_annotation_ids" in cases[0]
            else []
        )
        for label, rows in (("hit", hits), ("miss", misses)):
            if rows:
                chosen.append((label, sorted(rows, key=lambda row: row["image_id"])[0]))
    if not chosen:
        chosen = [("case", r) for r in report["cases"] if r["annotated_parts"]][:6]
    tiles, audit = [], []
    for label, case in chosen:
        row = images[case["image_id"]]
        with Image.open(args.data / row["file"]) as source:
            rgb = source.convert("RGB")
        w, h = rgb.size
        mask = np.zeros((h, w), dtype=np.uint8)
        for part in row["parts"]:
            if part["category"] == case["category"]:
                mask |= decode_mask(part["annotation"]["segmentation"], (h, w)).astype(np.uint8)
        rgb = Image.composite(
            Image.new("RGB", rgb.size, (255, 70, 70)), rgb, Image.fromarray(mask * 80)
        )
        draw = ImageDraw.Draw(rgb)
        for item in case["detections"]:
            detection = item["detection"]
            x, y = detection["point_xy"]
            color = "lime" if item["disposition"] == "hit" else "cyan"
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline="black")
            if "bbox_xyxy" in detection:
                draw.rectangle(detection["bbox_xyxy"], outline=color, width=2)
        rgb.thumbnail((600, 370))
        tile = Image.new("RGB", (640, 430), "white")
        tile.paste(rgb, ((640 - rgb.width) // 2, 35))
        draw = ImageDraw.Draw(tile)
        draw.text((10, 8), f"{case['category']} | {label} | image {row['image_id']}", fill="black")
        draw.text((10, 410), "Red: annotation. Green: hit. Cyan: other prediction.", fill="black")
        tile.save(args.out / f"{len(tiles):02d}.png")
        tiles.append(tile)
        audit.append({"label": label, "image_id": row["image_id"], "category": case["category"]})
    overview = Image.new("RGB", (1280, 430 * ((len(tiles) + 1) // 2)), "white")
    for index, tile in enumerate(tiles):
        overview.paste(tile, ((index % 2) * 640, (index // 2) * 430))
    overview.save(args.out / "overview.png")
    (args.out / "examples.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps({"tiles": len(tiles), "selection": "first image ID hit and miss per class"}))


if __name__ == "__main__":
    main()
