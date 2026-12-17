import argparse
import json
import time
from pathlib import Path

import numpy as np
from async_latest import Frame, LatestFrameWorker
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--service-ms", type=float, default=80)
    parser.add_argument("--period-ms", type=float, default=20)
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--max-age-ms", type=float, default=120)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = [json.loads(s) for s in (args.run / "manifest.jsonl").read_text().splitlines()]
    source = sorted(
        (s for s in source if s["input"]["camera"] == "agentview"),
        key=lambda s: s["input"]["frame_id"],
    )[: args.frames]
    images = []
    for row in source:
        with Image.open(args.run / row["input"]["image"]) as image:
            images.append(np.asarray(image.convert("RGB")).copy())
    calls = []

    def infer(frame):
        t = time.monotonic()
        time.sleep(args.service_ms / 1000)
        calls.append(
            dict(
                frame_id=frame.frame_id,
                arrival_s=frame.captured_s,
                started_s=t,
                ready_s=time.monotonic(),
            )
        )
        return dict(
            target_id=frame.target_id,
            pixel_sha256=frame.pixel_sha256,
            visibility="unknown",
            prediction_source="deliberate_service_stub",
        )

    worker = LatestFrameWorker(infer, max_age_s=args.max_age_ms / 1000)
    readings = []
    start = time.monotonic()
    try:
        for index, (row, image) in enumerate(zip(source, images, strict=True)):
            deadline = start + index * args.period_ms / 1000
            left = deadline - time.monotonic()
            if left > 0:
                time.sleep(left)
            captured = time.monotonic()
            frame = Frame(
                row["episode_id"],
                "agentview",
                row["input"]["frame_id"],
                captured,
                row["input"]["pixel_sha256"],
                row["input"]["target_id"],
                image,
            )
            t = time.perf_counter()
            worker.submit(frame)
            submit_s = time.perf_counter() - t
            snapshot = worker.snapshot()
            readings.append(dict(frame_id=frame.frame_id, submit_s=submit_s, snapshot=snapshot))
        time.sleep(args.service_ms / 1000 * 2)
    finally:
        stopped = worker.close()
    ready = [r for r in readings if r["snapshot"]["status"] == "observation"]
    ages = [r["snapshot"]["age_s"] for r in ready]
    report = dict(
        scope="Real local scheduler with replay RGB and injected service delay; no model inference",
        source=str(args.run),
        frames=len(source),
        service_delay_ms=args.service_ms,
        period_ms=args.period_ms,
        max_age_ms=args.max_age_ms,
        counts=worker.counts,
        inference_calls=len(calls),
        snapshot_coverage=len(ready) / len(readings),
        submit_latency_ms=dict(
            p50=float(np.percentile([r["submit_s"] for r in readings], 50) * 1000),
            p95=float(np.percentile([r["submit_s"] for r in readings], 95) * 1000),
        ),
        valid_observation_age_ms=None
        if not ages
        else dict(
            p50=float(np.percentile(ages, 50) * 1000), p95=float(np.percentile(ages, 95) * 1000)
        ),
        thread_stopped=stopped,
        actual_model_requests=0,
        end_to_end_speedup_proven=False,
        limitations=[
            "Service delay deliberately injected; not 4B latency or recognition",
            "Stub returns unknown; cached observation status is not actionable localization",
            "Synthetic wall-clock replay not MuJoCo control frequency or task success",
        ],
    )
    (args.out / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.out / "readings.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in readings), encoding="utf-8"
    )
    (args.out / "calls.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in calls), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
