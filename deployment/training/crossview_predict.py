import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from reliability_run import predict
from ultralytics import YOLO


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    if (
        hashlib.sha256(args.weights.read_bytes()).hexdigest()
        != "4e1ac1ebd0b4e243c55d21942d02ed02d2ed0da97848c99196c40378e743c437"
    ):
        raise ValueError("Frozen weights changed")
    rows = [json.loads(s) for s in (args.data / "manifest.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["split"] == "validation"]
    classes = json.loads((args.data / "plan.json").read_text())["classes"]
    model = YOLO(str(args.weights))
    predict(model, args.data, rows, classes, args.out, "validation")
    for index, row in enumerate(rows):
        result = model.predict(
            str(args.data / row["image"]),
            conf=0.05,
            imgsz=640,
            retina_masks=True,
            iou=0.7,
            device=0,
            verbose=False,
        )[0]
        labels = np.zeros((row["height"], row["width"]), np.uint8)
        if result.masks is not None:
            masks = result.masks.data.cpu().numpy()
            ids = result.boxes.cls.cpu().numpy().astype(int)
            confidence = result.boxes.conf.cpu().numpy()
            for order in np.argsort(confidence):
                labels[masks[order] > 0.5] = ids[order] + 1
        np.savez_compressed(args.out / f"{row['frame_id']}.npz", classes=labels)
        if index % 40 == 0:
            print("SEMANTICS", index + 1, len(rows), flush=True)
    (args.out / "complete.json").write_text(
        json.dumps(dict(frames=len(rows), split="validation", truth_inputs=False))
    )


if __name__ == "__main__":
    main()
