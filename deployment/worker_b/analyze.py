import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from dataset import load_dataset  # noqa: E402
from evaluate import evaluate  # noqa: E402


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2))


def main():
    plan = json.loads((ROOT / "runs/B_plan_20261203/plan.json").read_text(encoding="utf-8"))
    data, all_samples = load_dataset(Path(plan["dataset"]) / "manifest.jsonl")
    selected = {s["sample_id"] for s in plan["samples"]}
    samples = [s for s in all_samples if s["sample_id"] in selected]
    out = ROOT / "runs/B_visual_20261203"
    assert (out / "complete.json").exists(), "All predictions must complete before labels are read"
    predictions = [
        json.loads(line) for line in (out / "predictions.jsonl").read_text().splitlines()
    ]
    assert len(predictions) == 48
    evaluations = {}
    for temperature in plan["temperatures"]:
        subset = [p for p in predictions if p["temperature"] == temperature]
        assert len(subset) == 24 and len({p["sample_id"] for p in subset}) == 24
        result = evaluate(data, samples, subset)
        evaluations[temperature] = result
        write(out / f"evaluation_temperature_{temperature}.json", result)
    labels = {s["sample_id"]: json.loads((data / s["annotation"]).read_text()) for s in samples}
    by_image = {}
    for sample in samples:
        by_image.setdefault(sample["input"]["image"], []).append(sample)
    overlays = out / "overlays"
    overlays.mkdir()
    for index, (image_path, group) in enumerate(by_image.items()):
        sheet = Image.new("RGB", (512 * len(group), 560 * 2), "white")
        for row, temperature in enumerate(plan["temperatures"]):
            detail = {d["sample_id"]: d for d in evaluations[temperature]["details"]}
            for col, sample in enumerate(group):
                sid = sample["sample_id"]
                original = Image.open(data / image_path).convert("RGB")
                tile = original.resize((512, 512))
                draw = ImageDraw.Draw(tile)
                label = labels[sid]
                truth = label.get("bbox_xyxy_norm")
                if truth:
                    draw.rectangle([round(v * 512) for v in truth], outline="lime", width=2)
                pred = next(
                    p
                    for p in predictions
                    if p["sample_id"] == sid and p["temperature"] == temperature
                )
                try:
                    selection = json.loads(pred["selection"])
                    box, anchor = selection["bbox_xyxy_norm"], selection["anchor_xy_norm"]
                    if box:
                        draw.rectangle([round(v * 512) for v in box], outline="red", width=3)
                    if anchor:
                        x, y = [round(v * 511) for v in anchor]
                        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="red")
                except (TypeError, ValueError, KeyError):
                    pass
                origin = (col * 512, row * 560 + 48)
                sheet.paste(tile, origin)
                text = (
                    f"T={temperature} {sample['input']['target_id']} "
                    f"valid={detail[sid]['format_valid']} hit={detail[sid]['anchor_on_target']}\n"
                    f"truth_visible={detail[sid]['truth_visible']} green=truth red=prediction"
                )
                ImageDraw.Draw(sheet).text((col * 512 + 5, row * 560 + 3), text, fill="black")
        sheet.save(overlays / f"frame_{index:02}.png")
    usage = dict(prompt_tokens=0, completion_tokens=0)
    for prediction in predictions:
        for key in usage:
            usage[key] += (prediction.get("usage") or {}).get(key, 0)
    timings = [p["latency_s"] for p in predictions]
    inferred = [p["response"]["diagnostics"]["inference_s"] for p in predictions if "response" in p]
    summary = dict(
        unique_images=len(by_image),
        task_indices=3,
        queries=24,
        requests=len(predictions),
        truth_counts=dict(
            Counter(
                "visible"
                if v["visible_pixels"]
                else "absent"
                if not v["in_scene"]
                else "nonvisible"
                for v in labels.values()
            )
        ),
        usage=usage,
        usage_missing=sum(p.get("usage") is None for p in predictions),
        latency_s=dict(
            p50=float(np.percentile(timings, 50)), p95=float(np.percentile(timings, 95))
        ),
        request_wall_sum_s=sum(timings),
        server_inference_sum_s=sum(inferred),
        gpu_peak_allocated_mib=max(
            p["response"]["diagnostics"]["peak_allocated_mib"][0]
            for p in predictions
            if "response" in p
        ),
        per_temperature={
            str(t): {k: v for k, v in result.items() if k != "details"}
            for t, result in evaluations.items()
        },
        annotations_read_only_after_complete=True,
    )
    write(out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
