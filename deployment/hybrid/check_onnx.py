import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from onnx_locator import OnnxLocator
from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from reliability_score import score_frame  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    artifact = json.loads((ROOT / "runs/A_hybrid_20261204_onnx/artifact.json").read_text())
    locator = OnnxLocator(
        ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx",
        artifact["manifest"]["sha256"],
        ROOT / "runs/A_hybrid_20261204_ort_deps",
    )
    data = ROOT / "runs/A_reliability_20261203_r2_prepared_v2"
    rows = [json.loads(s) for s in (data / "manifest.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["split"] == "validation"][::10]
    baseline = {
        r["frame_id"]: r
        for r in map(
            json.loads,
            (ROOT / "runs/A_reliability_20261203_r2_remote/validation_epoch24_detections.jsonl")
            .read_text()
            .splitlines(),
        )
    }
    predictions, details, timings = [], [], []
    for index, row in enumerate(rows):
        rgb = np.asarray(Image.open(data / row["image"]).convert("RGB"))
        prediction = locator.observe(rgb, row["frame_id"], time.monotonic())
        predictions.append(prediction)
        truth = np.load(data / row["mask"], allow_pickle=False)["instance_map"]
        old = score_frame(row, truth, baseline[row["frame_id"]]["detections"], 0.05)
        new = score_frame(row, truth, prediction["detections"], 0.05)
        for before, after in zip(old, new, strict=True):
            details.append(
                dict(
                    frame_id=row["frame_id"],
                    target=before["target"],
                    before_hit=before["hit"],
                    after_hit=after["hit"],
                    before_anchor=before["anchor_xy"],
                    after_anchor=after["anchor_xy"],
                )
            )
        timings.append(
            dict(
                index=index,
                elapsed_s=prediction["model_pipeline_s"],
                forward_s=prediction["forward_s"],
            )
        )
        print("ONNX", index, prediction["model_pipeline_s"], flush=True)
    summary = dict(
        frames=len(rows),
        queries=len(details),
        baseline_hits=sum(d["before_hit"] for d in details),
        onnx_hits=sum(d["after_hit"] for d in details),
        changed_hit_decisions=sum(d["before_hit"] != d["after_hit"] for d in details),
        warm_p50_s=float(np.median([t["elapsed_s"] for t in timings[3:]])),
        warm_p95_s=float(np.percentile([t["elapsed_s"] for t in timings[3:]], 95)),
        source_sha256=artifact["manifest"]["source_sha256"],
        onnx_sha256=artifact["manifest"]["sha256"],
        scope="16 fixed old validation frames, export compatibility only",
    )
    for name, value in [("summary", summary), ("details", details), ("timings", timings)]:
        (args.out / f"{name}.json").write_text(json.dumps(value, indent=2))
    (args.out / "predictions.jsonl").write_text("".join(json.dumps(p) + "\n" for p in predictions))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
