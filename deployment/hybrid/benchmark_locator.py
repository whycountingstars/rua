import argparse
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
from locator_client import LocatorClient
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
    data = ROOT / "runs/A_reliability_20261203_r2_prepared_v2"
    rows = [json.loads(s) for s in (data / "manifest.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["split"] == "validation"][::10]
    plan = dict(
        frame_ids=[r["frame_id"] for r in rows],
        selection="Every10th task8 validation frame in frozen manifest order",
        same_decoded_pixels=True,
        warm_exclude_frames=3,
        scope=(
            "Observation-to-local-decision-host perception only; no VLA, planner or robot actions"
        ),
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    remote = LocatorClient(
        "http://127.0.0.1:18847", "4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13"
    )
    local = OnnxLocator(
        ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx",
        "753de00d50f3b4475ac91e66b76d6aea8df9ad3236ffa7d6c12b471829394dbb",
        ROOT / "runs/A_hybrid_20261204_ort_deps",
    )
    timings, predictions, details = [], [], []
    for index, row in enumerate(rows):
        pixels = np.asarray(Image.open(data / row["image"]).convert("RGB"))
        buffer = io.BytesIO()
        Image.fromarray(pixels).save(buffer, format="JPEG", quality=85, subsampling=0)
        decoded = np.asarray(Image.open(io.BytesIO(buffer.getvalue())).convert("RGB"))
        started = time.monotonic()
        r = remote.observe(pixels, row["frame_id"], started)
        remote_s = time.monotonic() - started
        started = time.monotonic()
        local_prediction = local.observe(decoded, row["frame_id"], started)
        local_s = time.monotonic() - started
        if r["pixel_sha256"] != local_prediction["pixel_sha256"]:
            raise ValueError("Matched benchmark compared different RGB")
        truth = np.load(data / row["mask"], allow_pickle=False)["instance_map"]
        remote_details = score_frame(row, truth, r["detections"], 0.05)
        local_details = score_frame(row, truth, local_prediction["detections"], 0.05)
        for before, after in zip(remote_details, local_details, strict=True):
            details.append(
                dict(
                    frame_id=row["frame_id"],
                    target=before["target"],
                    remote_hit=before["hit"],
                    local_hit=after["hit"],
                )
            )
        timings.append(
            dict(
                frame_id=row["frame_id"],
                remote_s=remote_s,
                local_s=local_s,
                remote_compute_s=r["model_pipeline_s"],
                local_compute_s=local_prediction["model_pipeline_s"],
                warm=index >= 3,
            )
        )
        predictions.append(dict(frame_id=row["frame_id"], remote=r, local=local_prediction))
        print("PAIRED_LOCATOR", index, remote_s, local_s, flush=True)
    warm = [t for t in timings if t["warm"]]
    summary = dict(
        frames=len(rows),
        queries=len(details),
        remote_hits=sum(d["remote_hit"] for d in details),
        local_hits=sum(d["local_hit"] for d in details),
        changed_hit_decisions=sum(d["remote_hit"] != d["local_hit"] for d in details),
        latency={
            name: dict(
                p50_s=float(np.median([t[name + "_s"] for t in warm])),
                p95_s=float(np.percentile([t[name + "_s"] for t in warm], 95)),
            )
            for name in ["remote", "local"]
        },
        end_to_end_task_speedup_proven=False,
        token_reduction_evaluated=False,
        scope=plan["scope"],
    )
    summary["latency_ratios"] = {
        p: summary["latency"]["local"][p] / summary["latency"]["remote"][p]
        for p in ["p50_s", "p95_s"]
    }
    for name, value in [("summary", summary), ("timings", timings), ("details", details)]:
        (args.out / f"{name}.json").write_text(json.dumps(value, indent=2))
    (args.out / "predictions.jsonl").write_text("".join(json.dumps(p) + "\n" for p in predictions))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
