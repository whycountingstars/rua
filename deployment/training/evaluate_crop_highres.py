import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from part_crop_highres import ROOT, load_refiner
from PIL import Image
from torchvision.ops import nms


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--parents", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    module = load_refiner()
    checkpoint_path = ROOT / "runs/A_part_crop_highres_20261209_v1/best.pt"
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    model = module.Refiner().cuda().eval()
    model.load_state_dict(checkpoint["model"])
    parents = defaultdict(list)
    classes = {name.split(":")[0]: name for name in module.CLASSES}
    for path in args.parents:
        for row in read_rows(path):
            if row["category"] in classes and row["confidence"] >= 0.1:
                parents[row["image_id"]].append(row)
    inputs = ROOT / "runs/A_official_parts_20261209_v1/local/png_inputs/inputs.jsonl"
    plan = {
        "crop_size": 256,
        "parent_threshold": 0.1,
        "parent_nms_iou": 0.5,
        "max_parents_per_category": 10,
        "checkpoint_sha256": hashlib.sha256(checkpoint_path.read_bytes()).hexdigest(),
        "checkpoint_internal_selection": checkpoint["metrics"],
        "parent_files": {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in args.parents
        },
        "input_manifest_sha256": hashlib.sha256(inputs.read_bytes()).hexdigest(),
        "inference_uses_no_annotations": True,
        "threshold_chosen_on_internal_training_selection_only": True,
    }
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    predictions, attempts = [], []
    for row in read_rows(inputs):
        proposals = []
        for category, part_category in classes.items():
            selected = [p for p in parents[row["image_id"]] if p["category"] == category]
            if not selected:
                continue
            keep = nms(
                torch.tensor([p["bbox_xyxy"] for p in selected], dtype=torch.float32),
                torch.tensor([p["confidence"] for p in selected], dtype=torch.float32),
                0.5,
            )[:10]
            proposals.extend(
                {
                    "category": part_category,
                    "parent_bbox_xyxy": selected[int(i)]["bbox_xyxy"],
                    "parent_confidence": selected[int(i)]["confidence"],
                }
                for i in keep
            )
        path = inputs.parent / row["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
        rgb = np.asarray(Image.open(path).convert("RGB"))
        assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
        torch.cuda.synchronize()
        started = time.perf_counter()
        try:
            localized = module.predict_crops(
                model, rgb, proposals, checkpoint["metrics"]["threshold"]
            )
            torch.cuda.synchronize()
            latency = time.perf_counter() - started
            common = {"image_id": row["image_id"], "pixel_sha256": row["pixel_sha256"]}
            predictions.extend({**prediction, **common} for prediction in localized)
            attempts.append(
                {**common, "status": "ok", "latency_s": latency, "crops": len(proposals)}
            )
        except Exception as exc:
            attempts.append(
                {
                    "image_id": row["image_id"],
                    "pixel_sha256": row["pixel_sha256"],
                    "status": "failed",
                    "latency_s": time.perf_counter() - started,
                    "error": str(exc),
                }
            )
    for name, rows in (("predictions", predictions), ("attempts", attempts)):
        (args.out / f"{name}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
    print(json.dumps({"images": len(attempts), "predictions": len(predictions)}))


if __name__ == "__main__":
    main()
