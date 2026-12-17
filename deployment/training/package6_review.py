import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from reliability_score import score_frame, summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(s) for s in (args.data / "manifest.jsonl").read_text().splitlines()]
    lookup = {r["frame_id"]: r for r in rows}
    if len(lookup) != len(rows):
        raise ValueError("Duplicate frame IDs")
    pair = json.loads((args.result / "frozen_pair.json").read_text())
    if (
        hashlib.sha256((args.data / "manifest.jsonl").read_bytes()).hexdigest()
        != pair["manifest_sha256"]
    ):
        raise ValueError("Manifest changed after freeze")
    truth = {}
    for row in rows:
        path = args.data / row["image"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["image_sha256"]:
            raise ValueError("Image SHA mismatch")
        pixels = np.asarray(Image.open(path).convert("RGB"))
        if hashlib.sha256(pixels.tobytes()).hexdigest() != row["pixel_sha256"]:
            raise ValueError("Decoded RGB mismatch")
        mask = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        for item in row["instances"]:
            if int((mask == item["mask_id"]).sum()) != item["visible_pixels"]:
                raise ValueError("Truth instance area mismatch")
        truth[row["frame_id"]] = mask
    summaries, all_details, predictions_by_model = {}, {}, {}
    for kind, threshold in [
        ("dense", pair["dense_threshold"]),
        ("yolo", pair["baseline_threshold"]),
    ]:
        predictions = [
            json.loads(s)
            for s in (args.result / kind / "test_detections.jsonl").read_text().splitlines()
        ]
        if len(predictions) != len(rows) or {p["frame_id"] for p in predictions} != set(lookup):
            raise ValueError("Missing or duplicated predictions")
        predictions_by_model[kind] = {p["frame_id"]: p["detections"] for p in predictions}
        details = []
        for pred in predictions:
            row = lookup[pred["frame_id"]]
            if pred["image_sha256"] != row["image_sha256"]:
                raise ValueError("Wrong-frame prediction")
            scored = score_frame(row, truth[row["frame_id"]], pred["detections"], threshold)
            for d in scored:
                d["mode"] = row["mode"]
                d["primary"] = d["target"] == row["primary_target"]
            details.extend(scored)
        expected = json.loads((args.result / kind / "result.json").read_text())
        all_details[kind] = details
        summaries[kind] = {}
        timings = json.loads((args.result / kind / "test_timings.json").read_text())
        for mode in ["native", "low256"]:
            values = [d for d in details if d["mode"] == mode]
            summary = summarize(values)
            if summary["hits"] != expected["modes"][mode]["all"]["hits"]:
                raise ValueError("Remote/local score disagreement")
            sizes = {}
            for low, high in [(1, 16), (16, 64), (64, 256), (256, 1024), (1024, 10**9)]:
                selected = [d for d in values if low <= d["visible_pixels"] < high]
                sizes[f"{low}_to_{high - 1}"] = dict(
                    queries=len(selected), hits=sum(d["hit"] for d in selected)
                )
            warm = [t for t in timings if t["warm"] and lookup[t["frame_id"]]["mode"] == mode]
            field = "pipeline_s" if kind == "dense" else "total_with_anchor_s"
            latencies = np.array([t[field] for t in warm])
            summaries[kind][mode] = dict(
                all=summary,
                primary=summarize([d for d in values if d["primary"]]),
                size_bins=sizes,
                false_visible=expected["modes"][mode]["false_visible"],
                zero_visible=expected["modes"][mode]["zero_visible_queries"],
                all_targets_correct_frames=expected["modes"][mode][
                    "all_visible_targets_correct_frames"
                ],
                frames=expected["modes"][mode]["frames_with_visible_targets"],
                latency=dict(
                    p50_s=float(np.median(latencies)),
                    p95_s=float(np.percentile(latencies, 95)),
                    warm_samples=len(warm),
                    scope=(
                        "Node-local JPEG decode/preprocess/model/anchor; "
                        "excludes network/planner/actions"
                    ),
                ),
            )
    paired = {}
    base = {(d["frame_id"], d["target"]): d for d in all_details["yolo"]}
    for mode in ["native", "low256"]:
        selected = [d for d in all_details["dense"] if d["mode"] == mode]
        paired[mode] = dict(
            both_correct=sum(
                d["hit"] and base[d["frame_id"], d["target"]]["hit"] for d in selected
            ),
            dense_only=sum(
                d["hit"] and not base[d["frame_id"], d["target"]]["hit"] for d in selected
            ),
            yolo_only=sum(
                not d["hit"] and base[d["frame_id"], d["target"]]["hit"] for d in selected
            ),
            both_wrong=sum(
                not d["hit"] and not base[d["frame_id"], d["target"]]["hit"] for d in selected
            ),
        )
    acceptance = dict(
        results=summaries,
        paired=paired,
        inputs_verified=len(rows),
        visible_queries_per_model=len(all_details["dense"]),
        threshold_freeze=pair,
        candidate_replaced=False,
        passes_all_native_low_primary_wrist=all(
            result["all"]["hit_rate"] > 0.9
            and result["primary"]["hit_rate"] > 0.9
            and result["all"]["breakdown"]["camera"]["robot0_eye_in_hand"]["hit_rate"] > 0.9
            for result in summaries["dense"].values()
        ),
        real_robot=False,
        model_control_actions=0,
    )
    (args.out / "acceptance.json").write_text(json.dumps(acceptance, indent=2))
    (args.out / "details.json").write_text(json.dumps(all_details, indent=2))
    cases = []
    used = set()
    for d in all_details["dense"]:
        if d["hit"] or d["mode"] != "native" or d["camera"] != "robot0_eye_in_hand":
            continue
        group = (d["category"], d["visible_pixels"] < 64)
        if group not in used:
            used.add(group)
            cases.append(d)
        if len(cases) == 6:
            break
    canvas = Image.new("RGB", (1024, len(cases) * 380), "white")
    for index, case in enumerate(cases):
        row = lookup[case["frame_id"]]
        image = Image.open(args.data / row["image"]).convert("RGB")
        draw = ImageDraw.Draw(image)
        instance = next(i for i in row["instances"] if i["target"] == case["target"])
        box = instance["bbox_xyxy"]
        if box:
            draw.rectangle(
                [box[0], box[1], max(box[0], box[2] - 1), max(box[1], box[3] - 1)],
                outline="lime",
                width=2,
            )
        for kind, color in [("dense", "red"), ("yolo", "cyan")]:
            ds = [
                p
                for p in predictions_by_model[kind][case["frame_id"]]
                if p["category"] == case["category"]
            ]
            if ds and ds[0]["anchor_xy"] is not None:
                x, y = ds[0]["anchor_xy"]
                draw.ellipse((x - 5, y - 5, x + 5, y + 5), outline=color, width=3)
        y = index * 380
        canvas.paste(image.resize((360, 360)), (0, y + 20))
        if box:
            cx, cy = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
            roi = image.crop(
                (max(0, cx - 48), max(0, cy - 48), min(640, cx + 48), min(640, cy + 48))
            )
            canvas.paste(roi.resize((360, 360), resample=Image.Resampling.NEAREST), (370, y + 20))
        ImageDraw.Draw(canvas).text(
            (740, y + 40),
            (
                f"{case['target']}\nvisible pixels: {case['visible_pixels']}\n"
                f"Dense hit: {case['hit']}\n"
                f"YOLO hit: {base[case['frame_id'], case['target']]['hit']}\n"
                "green: truth bbox\nred: dense point\ncyan: YOLO point"
            ),
            fill="black",
        )
    canvas.save(args.out / "failures.png")
    (args.out / "failure_cases.json").write_text(json.dumps(cases, indent=2))
    print(json.dumps(dict(paired=paired, passed=acceptance["passes_all_native_low_primary_wrist"])))


if __name__ == "__main__":
    main()
