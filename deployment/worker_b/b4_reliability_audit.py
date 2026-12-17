import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from segmentation_locator import TargetQuery, resolve_detection  # noqa: E402


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def failures_in_order(records):
    segments, current = [], []
    for row in sorted(records, key=lambda r: r["simulation_time_s"]):
        if row["visible_pixels"] and not row["hit"]:
            current.append(row)
        elif current:
            segments.append(current)
            current = []
    if current:
        segments.append(current)
    return [
        dict(
            camera=run[0]["camera"],
            target=run[0]["target"],
            observations=len(run),
            first_frame=run[0]["frame_id"],
            last_frame=run[-1]["frame_id"],
            first_simulation_time_s=run[0]["simulation_time_s"],
            last_simulation_time_s=run[-1]["simulation_time_s"],
            observed_span_s=run[-1]["simulation_time_s"] - run[0]["simulation_time_s"],
            min_visible_pixels=min(r["visible_pixels"] for r in run),
            max_visible_pixels=max(r["visible_pixels"] for r in run),
        )
        for run in segments
    ]


def counts(rows):
    visible = [r for r in rows if r["visible_pixels"]]
    return dict(
        visible=len(visible),
        hits=sum(r["hit"] for r in visible),
        refused=sum(r["refused"] for r in visible),
        rate=sum(r["hit"] for r in visible) / len(visible) if visible else None,
    )


def audit(data, result, split, threshold, output, expected, source):
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid frozen threshold")
    manifest = data / "manifest.jsonl"
    rows = [r for r in read_rows(manifest) if r["split"] == split]
    predictions = read_rows(result)
    lookup = {r["frame_id"]: r for r in rows}
    if len(lookup) != len(rows) or len(predictions) != len(rows):
        raise ValueError("Missing or duplicated input frame")
    if {p["frame_id"] for p in predictions} != set(lookup):
        raise ValueError("Prediction frames differ from manifest")
    if len({p["frame_id"] for p in predictions}) != len(predictions):
        raise ValueError("Duplicated prediction frame")
    details, invisible, absent, all_frame = [], [], [], []
    evidence = {str(manifest): digest(manifest), str(result): digest(result)}
    source_times = {}
    for source_manifest in sorted(source.glob("*/manifest.jsonl")):
        evidence[str(source_manifest)] = digest(source_manifest)
        for sample in read_rows(source_manifest):
            frame = source_manifest.parent.name + "__" + Path(sample["input"]["image"]).stem
            value = sample["input"]["simulation_time_s"]
            if frame in source_times and source_times[frame] != value:
                raise ValueError("Inconsistent source capture time")
            source_times[frame] = value
    for prediction in predictions:
        row = lookup[prediction["frame_id"]]
        simulation_time_s = source_times[row["frame_id"]]
        image_path, mask_path = data / row["image"], data / row["mask"]
        image_digest = digest(image_path)
        if image_digest != prediction["image_sha256"] or image_digest != row["image_sha256"]:
            raise ValueError("Image file digest mismatch")
        with Image.open(image_path) as image:
            rgb = np.asarray(image.convert("RGB"))
        if hashlib.sha256(rgb.tobytes()).hexdigest() != row["pixel_sha256"]:
            raise ValueError("RGB pixel digest mismatch")
        truth = np.load(mask_path, allow_pickle=False)["instance_map"]
        if truth.shape != rgb.shape[:2]:
            raise ValueError("Mask/image shape mismatch")
        evidence[str(image_path)] = image_digest
        evidence[str(mask_path)] = digest(mask_path)
        instances = row["instances"]
        scene_categories = {i["category"] for i in instances}
        for detection in prediction["detections"]:
            if (
                detection["confidence"] >= threshold
                and detection["category"] not in scene_categories
            ):
                absent.append(dict(frame_id=row["frame_id"], detection=detection))
        visible_by_category = defaultdict(list)
        for item in instances:
            if int((truth == item["mask_id"]).sum()) != item["visible_pixels"]:
                raise ValueError("Instance visible area mismatch")
            if item["visible_pixels"]:
                visible_by_category[item["category"]].append(item)
        ranks = {}
        for items in visible_by_category.values():
            items.sort(key=lambda i: (i["bbox_xyxy"][0] + i["bbox_xyxy"][2], i["bbox_xyxy"][1]))
            ranks.update({i["target"]: rank for rank, i in enumerate(items)})
        frame_details = []
        for item in instances:
            unique_category = sum(i["category"] == item["category"] for i in instances) == 1
            rank = ranks.get(item["target"])
            query = TargetQuery(item["target"], item["category"], rank)
            selected = resolve_detection(prediction["detections"], query, threshold)
            point = None if selected is None else selected["anchor_xy"]
            hit = False
            if point is not None:
                x, y = point
                if not (0 <= x < truth.shape[1] and 0 <= y < truth.shape[0]):
                    raise ValueError("Detection anchor outside original image")
                hit = bool(truth[y, x] == item["mask_id"])
            record = dict(
                frame_id=row["frame_id"],
                target=item["target"],
                category=item["category"],
                camera=row["camera"],
                simulation_time_s=simulation_time_s,
                visible_pixels=item["visible_pixels"],
                hit=hit,
                refused=selected is None,
                anchor_xy=point,
                confidence=None if selected is None else selected["confidence"],
                temporal_truth_state=row.get("temporal_truth", {}).get("state"),
                primary=item["target"] == row.get("primary_target"),
                unique_scene_category=unique_category,
            )
            details.append(record)
            frame_details.append(record)
            if not item["visible_pixels"]:
                invisible.append(record)
        visible_frame = [d for d in frame_details if d["visible_pixels"]]
        all_frame.append(
            dict(
                frame_id=row["frame_id"],
                camera=row["camera"],
                simulation_time_s=simulation_time_s,
                all_visible_hit=all(d["hit"] for d in visible_frame),
                visible=len(visible_frame),
            )
        )
    summary = counts(details)
    if expected and (summary["hits"], summary["visible"]) != tuple(expected):
        raise ValueError("Independent rescoring does not match reported headline")
    groups = defaultdict(list)
    for row in details:
        groups[row["camera"], row["target"]].append(row)
    runs = [run for records in groups.values() for run in failures_in_order(records)]
    runs.sort(key=lambda r: (r["observations"], r["observed_span_s"]), reverse=True)
    invisible_unique = [r for r in invisible if r["unique_scene_category"]]
    by_camera = {}
    for camera in sorted({r["camera"] for r in details}):
        camera_rows = [r for r in details if r["camera"] == camera]
        frames = [r for r in all_frame if r["camera"] == camera]
        by_camera[camera] = dict(
            **counts(camera_rows),
            complete_frames=sum(r["all_visible_hit"] for r in frames),
            frame_count=len(frames),
            primary=counts([r for r in camera_rows if r["primary"]]),
        )
    report = dict(
        split=split,
        threshold=threshold,
        frames=len(rows),
        visible=summary,
        primary=counts([r for r in details if r["primary"]]),
        by_camera=by_camera,
        all_visible_complete_frames=sum(r["all_visible_hit"] for r in all_frame),
        no_visible_frames=sum(r["visible"] == 0 for r in all_frame),
        invisible_queries=len(invisible),
        unique_category_invisible_queries=len(invisible_unique),
        false_visible_unique_category=sum(not r["refused"] for r in invisible_unique),
        invisible_false_visible_by_category=dict(
            Counter(r["category"] for r in invisible_unique if not r["refused"])
        ),
        absent_category_detections=len(absent),
        absent_category_frames=len({r["frame_id"] for r in absent}),
        longest_visible_failure_runs=runs[:20],
        current_test_is_known_diagnostic=True,
        robot_actions=0,
        model_requests=0,
        note="Run spans are sampled simulation time, not wall-time dropout or task success",
    )
    output.mkdir(exist_ok=False)
    for name, value in [
        ("summary", report),
        ("details", details),
        ("invisible", invisible),
        ("absent", absent),
        ("failure_runs", runs),
        ("frames", all_frame),
        ("source_sha256", evidence),
    ]:
        (output / f"{name}.json").write_text(json.dumps(value, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--split", choices=["test", "validation"], required=True)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--expected", nargs=2, type=int)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = audit(
        args.data, args.predictions, args.split, args.threshold,
        args.out, args.expected, args.source,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
