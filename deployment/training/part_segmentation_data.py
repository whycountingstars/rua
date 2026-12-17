import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mask-dependencies", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.mask_dependencies.absolute()))
    from pycocotools import mask as mask_utils

    manifest = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"annotations": [], "source": str(args.data), "classes": manifest["classes"]}
    for row in manifest["images"]:
        if row["status"] != "ok":
            raise ValueError("Missing source image")
        h, w = row["source_image"]["height"], row["source_image"]["width"]
        output = args.out / row["label_file"]
        output.parent.mkdir(parents=True, exist_ok=True)
        labels = []
        for part in row["parts"]:
            annotation = part["annotation"]
            segmentation = annotation["segmentation"]
            if isinstance(segmentation, list):
                segmentation = mask_utils.merge(mask_utils.frPyObjects(segmentation, h, w))
            elif isinstance(segmentation["counts"], list):
                segmentation = mask_utils.frPyObjects(segmentation, h, w)
            decoded = np.asarray(mask_utils.decode(segmentation), dtype=np.uint8)
            contours, _ = cv2.findContours(decoded, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                raise ValueError(f"Empty mask {annotation['id']}")
            contour = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(float)
            fallback = len(contour) < 3 or cv2.contourArea(contour.astype(np.float32)) == 0
            if fallback:
                ys, xs = np.where(decoded)
                x0, x1 = max(0, xs.min() - 0.5), min(w, xs.max() + 0.5)
                y0, y1 = max(0, ys.min() - 0.5), min(h, ys.max() + 0.5)
                contour = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
            reconstructed = np.zeros(decoded.shape, dtype=np.uint8)
            cv2.fillPoly(reconstructed, [np.rint(contour).astype(np.int32)], 1)
            intersection = np.count_nonzero(decoded & reconstructed)
            union = np.count_nonzero(decoded | reconstructed)
            report["annotations"].append(
                {
                    "id": annotation["id"],
                    "category": part["category"],
                    "split": row["split"],
                    "source_mask_pixels": int(np.count_nonzero(decoded)),
                    "polygon_iou": intersection / union if union else None,
                    "external_components": len(contours),
                    "tiny_rectangle_fallback": fallback,
                    "holes_and_other_components_preserved_in_scoring_only": True,
                }
            )
            normalized = contour / np.array([w, h])
            index = manifest["classes"].index(part["category"])
            labels.append(str(index) + " " + " ".join(f"{v:.8f}" for v in normalized.ravel()))
        output.write_text("\n".join(labels) + "\n", encoding="utf-8")
    report["count"] = len(report["annotations"])
    report["tiny_rectangle_fallbacks"] = sum(
        r["tiny_rectangle_fallback"] for r in report["annotations"]
    )
    report["polygon_iou_below_0_9"] = sum(r["polygon_iou"] < 0.9 for r in report["annotations"])
    (args.out / "conversion.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "annotations"}))


if __name__ == "__main__":
    main()
