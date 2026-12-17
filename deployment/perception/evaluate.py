import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from dataset import load_dataset, pixel_hash, read_jsonl, write_json
from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "coder4b"))
from observation import inverse_rotate_xyzw, validate_selection  # noqa: E402


def box_iou(left, right):
    x0, y0 = max(left[0], right[0]), max(left[1], right[1])
    x1, y1 = min(left[2], right[2]), min(left[3], right[3])
    intersection = max(0, x1 - x0) * max(0, y1 - y0)
    union = (
        (left[2] - left[0]) * (left[3] - left[1])
        + (right[2] - right[0]) * (right[3] - right[1])
        - intersection
    )
    return intersection / union if union else 0.0


def score_selection(selection, label, mask):
    result = dict(
        format_valid=False,
        identity_matches=False,
        anchor_on_target=False,
        bbox_iou=None,
        semantic_correct=False,
    )
    try:
        if isinstance(selection, str):
            selection = json.loads(selection)
        validate_selection(selection)
    except (ValueError, TypeError, KeyError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result
    result["format_valid"] = True
    result["identity_matches"] = selection["target_id"] == label["target_id"]
    if not result["identity_matches"]:
        return result
    visible = selection["visibility"] == "visible"
    if not mask.any():
        result["semantic_correct"] = not visible and (
            selection["visibility"] in {"unknown", "occluded"}
            if label["in_scene"]
            else selection["visibility"] == "absent"
        )
        result["false_visible"] = visible
        return result
    if not visible:
        result["abstained_on_visible"] = True
        return result
    height, width = mask.shape
    x, y = selection["anchor_xy_norm"]
    row, col = round(y * (height - 1)), round(x * (width - 1))
    result["anchor_row_col"] = [row, col]
    result["anchor_on_target"] = bool(mask[row, col])
    result["bbox_iou"] = box_iou(selection["bbox_xyxy_norm"], label["bbox_xyxy_norm"])
    result["semantic_correct"] = result["anchor_on_target"]
    return result


def evaluate(root, samples, predictions):
    expected = {sample["sample_id"]: sample for sample in samples}
    unknown = set(p["sample_id"] for p in predictions) - set(expected)
    if unknown:
        raise ValueError(f"Predictions for unexpected samples: {sorted(unknown)}")
    seen, details, labels = set(), [], {}
    for sample_id, sample in expected.items():
        label = json.loads((root / sample["annotation"]).read_text(encoding="utf-8"))
        with Image.open(root / sample["input"]["image"]) as image:
            rgb = np.asarray(image.convert("RGB"))
        if not (pixel_hash(rgb) == sample["input"]["pixel_sha256"] == label["pixel_sha256"]):
            raise ValueError("Image/manifest/label hash mismatch")
        mask = np.load(root / label["mask"], allow_pickle=False)["mask"].astype(bool)
        if (
            mask.shape != rgb.shape[:2]
            or int(mask.sum()) != label["visible_pixels"]
            or label["target_id"] != sample["input"]["target_id"]
        ):
            raise ValueError("Mask/target/label mismatch")
        labels[sample_id] = (label, mask)
    for prediction in predictions:
        sample_id = prediction["sample_id"]
        sample = expected[sample_id]
        if prediction.get("pixel_sha256") != sample["input"]["pixel_sha256"]:
            raise ValueError("Prediction belongs to a different image or lacks provenance")
        seen.add(sample_id)
        label, mask = labels[sample_id]
        scored = score_selection(prediction.get("selection"), label, mask)
        scored.update(
            sample_id=sample_id,
            truth_visible=bool(mask.any()),
            truth_in_scene=label["in_scene"],
            missing=False,
            latency_s=prediction.get("latency_s"),
            usage=prediction.get("usage"),
        )
        if scored["anchor_on_target"]:
            row, col = scored["anchor_row_col"]
            geometry = json.loads((root / sample["input"]["geometry"]).read_text())
            depth = np.load(root / sample["input"]["depth"], allow_pickle=False)["depth_m"]
            z = float(depth[row, col])
            if np.isfinite(z) and z > 0:
                k = np.array(geometry["intrinsic_K"])
                point = np.array(
                    [(col - k[0, 2]) * z / k[0, 0], (row - k[1, 2]) * z / k[1, 1], z, 1]
                )
                xyz = (np.array(geometry["extrinsic_cam2world"]) @ point)[:3]
                delta = xyz - np.array(geometry["eef_pos_world_m"])
                scored["verified_surface_point_world_m"] = xyz.tolist()
                scored["delta_eef_m"] = inverse_rotate_xyzw(
                    delta, geometry["eef_quat_xyzw"]
                ).tolist()
        details.append(scored)
    for sample_id in sorted(set(expected) - seen):
        label, mask = labels[sample_id]
        details.append(
            dict(
                sample_id=sample_id,
                missing=True,
                format_valid=False,
                identity_matches=False,
                anchor_on_target=False,
                semantic_correct=False,
                bbox_iou=None,
                truth_visible=bool(mask.any()),
                truth_in_scene=label["in_scene"],
            )
        )
    count = len(details)
    positives = [d for d in details if d["truth_visible"]]
    latencies = [d["latency_s"] for d in details if d.get("latency_s") is not None]
    ious = [d["bbox_iou"] for d in details if d["bbox_iou"] is not None]
    return dict(
        schema="rua.perception.evaluation.v1",
        expected_samples=len(samples),
        prediction_attempts=len(predictions),
        missing_samples=len(expected) - len(seen),
        evaluated_trials_including_missing=count,
        format_valid_rate=sum(d["format_valid"] for d in details) / count if count else None,
        semantic_correct_rate=sum(d["semantic_correct"] for d in details) / count
        if count
        else None,
        anchor_hit_rate_visible=sum(d["anchor_on_target"] for d in positives) / len(positives)
        if positives
        else None,
        bbox_iou_mean=float(np.mean(ious)) if ious else None,
        identity_mismatches=sum(d["format_valid"] and not d["identity_matches"] for d in details),
        false_visible_on_nonvisible=sum(d.get("false_visible", False) for d in details),
        latency_s=None
        if not latencies
        else dict(p50=float(np.percentile(latencies, 50)), p95=float(np.percentile(latencies, 95))),
        splits=dict(Counter(s["split"] for s in samples)),
        limitations=[
            "snapshot evaluation, not task success, temporal state or token savings",
            "3D values are same-frame depth surface points, not centre/pose accuracy",
            "semantic_correct for visible targets tests anchor membership; IoU is separate",
            "repeated predictions share an image and are not independent scenes",
        ],
        details=details,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--sample-id", action="append")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, samples = load_dataset(args.manifest)
    if args.sample_id:
        wanted = set(args.sample_id)
        samples = [s for s in samples if s["sample_id"] in wanted]
        if len(samples) != len(wanted):
            parser.error("Unknown sample-id filter")
    result = evaluate(root, samples, read_jsonl(args.predictions))
    if args.out.exists():
        parser.error("Output already exists")
    write_json(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
