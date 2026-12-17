import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.adapter_dir))
    from segmentation_locator import SegmentationLocator, TargetQuery

    result = json.loads((args.result / "result.json").read_text())
    checkpoint = args.result / "selected.pt"
    if not checkpoint.exists():
        checkpoint = args.result / "snapshot.pt"
    locator = SegmentationLocator(checkpoint, result["checkpoint_sha256"], result["threshold"])
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["split"] == "test"]
    predictions = {
        p["frame_id"]: p
        for p in [
            json.loads(line)
            for line in (args.result / "test_detections.jsonl").read_text().splitlines()
        ]
    }
    sample_indices = sorted(
        {
            0,
            1,
            len(rows) // 3,
            len(rows) // 3 + 1,
            2 * len(rows) // 3,
            2 * len(rows) // 3 + 1,
            len(rows) - 2,
            len(rows) - 1,
        }
    )
    checked = []
    for index in sample_indices:
        row = rows[index]
        rgb = np.asarray(Image.open(args.data / row["image"]).convert("RGB"))
        pixel_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
        assert pixel_sha == row["pixel_sha256"]
        observation = locator.observe(rgb, row["frame_id"], 1.0)
        reference = predictions[row["frame_id"]]["detections"]
        fresh = observation["detections"]
        assert len(reference) == len(fresh), "RGB adapter changed detection count"
        for before, after in zip(reference, fresh, strict=True):
            assert before["category"] == after["category"]
            assert np.max(np.abs(np.asarray(before["bbox_xyxy"]) - after["bbox_xyxy"])) < 1e-4
            assert before["anchor_xy"] == after["anchor_xy"]
        target = row.get("primary_target") or next(
            i["target"] for i in row["instances"] if i["visible_pixels"]
        )
        category = next(i["category"] for i in row["instances"] if i["target"] == target)
        answer = locator.select(
            observation, TargetQuery(target, category, 0), row["frame_id"], pixel_sha
        )
        assert answer["actionable"] is False
        checked.append(
            dict(frame_id=row["frame_id"], detections_match=True, selection=answer["selection"])
        )
    args.out.write_text(
        json.dumps(
            dict(
                status="passed",
                frames=len(checked),
                checkpoint_sha256=result["checkpoint_sha256"],
                checked=checked,
            ),
            indent=2,
        )
    )
    print(json.dumps(dict(status="passed", frames=len(checked))), flush=True)


if __name__ == "__main__":
    main()
