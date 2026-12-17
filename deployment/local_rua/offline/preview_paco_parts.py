import argparse
import hashlib
import io
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def preview(case, out):
    label, info = case["label"], case["image"]
    name = label.replace(":", "_")
    urls = list(
        dict.fromkeys(
            [
                info["coco_url"].replace("http:", "https:", 1),
                info["coco_url"],
                info.get("flickr_url", "").replace("http:", "https:", 1),
            ]
        )
    )
    errors = []
    for url in filter(None, urls):
        try:
            with urllib.request.urlopen(url, timeout=12) as response:
                raw = response.read()
            with Image.open(io.BytesIO(raw)) as opened:
                image = opened.convert("RGB")
            if image.size != (info["width"], info["height"]):
                raise ValueError("Downloaded image dimensions differ from annotation")
            break
        except Exception as exc:
            errors.append({"url": url, "error": str(exc)})
    else:
        return {"label": label, "status": "download_failed", "attempts": errors}
    (out / f"{name}.jpg").write_bytes(raw)
    from pycocotools import mask as mask_utils

    segmentation = case["part"]["segmentation"]
    if isinstance(segmentation, list):
        rle = mask_utils.merge(mask_utils.frPyObjects(segmentation, info["height"], info["width"]))
    elif isinstance(segmentation["counts"], list):
        rle = mask_utils.frPyObjects(segmentation, info["height"], info["width"])
    else:
        rle = segmentation
    decoded = mask_utils.decode(rle)
    mask = Image.fromarray(np.asarray(decoded, dtype=np.uint8) * 110)
    image = Image.composite(Image.new("RGB", image.size, (255, 40, 40)), image, mask)
    draw = ImageDraw.Draw(image)
    x, y, w, h = case["parent"]["bbox"]
    draw.rectangle((x, y, x + w, y + h), outline="yellow", width=3)
    image.thumbnail((600, 400))
    canvas = Image.new("RGB", (640, 450), "white")
    canvas.paste(image, ((640 - image.width) // 2, 35))
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 8), label + " | TRAIN ANNOTATION, NOT PREDICTION", fill="black")
    draw.text((12, 430), "Red: annotated part. Yellow: its parent object.", fill="black")
    canvas.save(out / f"{name}_overlay.png")
    return {
        "label": label,
        "status": "ok",
        "image_id": info["id"],
        "part_annotation_id": case["part"]["id"],
        "parent_annotation_id": case["parent"]["id"],
        "image_sha256": hashlib.sha256(raw).hexdigest(),
        "source_url": url,
        "image_license_id": info.get("license"),
        "split": "train",
        "overlay": f"{name}_overlay.png",
        "model_prediction": False,
        "rasterization": "pycocotools 2.0.11; original segmentation retained in subset",
        "mask_pixels": int(np.count_nonzero(decoded)),
        "attempts": errors,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path)
    args = parser.parse_args()
    if args.mask_dependencies:
        sys.path.insert(0, str(args.mask_dependencies.absolute()))
    args.out.mkdir(parents=True, exist_ok=False)
    examples = json.loads(args.summary.read_text(encoding="utf-8"))["train"]["examples"]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda case: preview(case, args.out), examples))
    available = [row for row in rows if row["status"] == "ok"]
    if available:
        canvas = Image.new("RGB", (1280, 450 * ((len(available) + 1) // 2)), "white")
        for index, row in enumerate(available):
            with Image.open(args.out / row["overlay"]) as tile:
                canvas.paste(tile, ((index % 2) * 640, (index // 2) * 450))
        canvas.save(args.out / "overview.png")
    (args.out / "manifest.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "requested": len(rows),
                "downloaded_and_previewed": len(available),
                "model_predictions": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
