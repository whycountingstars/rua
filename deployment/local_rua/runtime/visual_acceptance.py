import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/hybrid"))

from onnx_locator import OnnxLocator  # noqa: E402

ALIASES = {
    "cream_cheese_box": "cream_cheese",
    "black_bowl": "akita_black_bowl",
    "white_mug": "porcelain_mug",
    "yellow_and_white_mug": "white_yellow_mug",
}


def category(name):
    value = name.strip().lower().replace(" ", "_")
    return ALIASES.get(value, value)


def world_point(capture, xy):
    x, y = (int(round(v)) for v in xy)
    if not 0 <= x < capture["depth"].shape[1] or not 0 <= y < capture["depth"].shape[0]:
        return None
    depth = float(capture["depth"][y, x])
    if not np.isfinite(depth) or depth <= 0:
        return None
    ray = np.linalg.solve(capture["intrinsic"], [x, y, 1]) * depth
    return (capture["cam2world"] @ np.r_[ray, 1])[:3]


def select_unique(detections, noun, threshold=0.35):
    found = [
        d for d in detections if d["category"] == category(noun) and d["confidence"] >= threshold
    ]
    return found[0] if len(found) == 1 else None


class LearnedVision:
    def __init__(self, out, ledger, locator=None):
        profile = json.loads((ROOT / "deployment/hybrid/profile.json").read_text())
        self.out, self.ledger, self.index = Path(out), ledger, 0
        self.out.mkdir(parents=True, exist_ok=True)
        self.locator = locator or OnnxLocator(
            ROOT / profile["locator_relative_to_project"],
            profile["locator_sha256"],
            ROOT / "runs/A_hybrid_20261204_ort_deps",
        )

    def observe(self, simulation):
        start = time.monotonic()
        captured = simulation.capture()
        captured_done = time.monotonic()
        frame_id = f"frame_{self.index:04d}"
        self.index += 1
        prediction = self.locator.observe(captured["rgb"], frame_id, captured["captured_s"])
        end = time.monotonic()
        self.ledger.record_call(
            "vision",
            model="YOLO11s-seg-r2-ONNX-CPU",
            submitted_s=captured_done,
            finished_s=end,
            blocking_intervals_s=[(captured_done, end)],
            usage_applicable=False,
            server_inference_s=prediction["model_pipeline_s"],
            request_id=frame_id,
        )
        path = self.out / f"{frame_id}.png"
        Image.fromarray(captured["rgb"]).save(path)
        np.savez_compressed(
            self.out / f"{frame_id}_rgbd.npz",
            depth=captured["depth"],
            intrinsic=captured["intrinsic"],
            cam2world=captured["cam2world"],
        )
        prediction.update(
            capture_wall_s=captured_done - start,
            rgb_file=path.name,
            eef_world_m=captured["eef_world_m"].tolist(),
        )
        with (self.out / "observations.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(prediction) + "\n")
        captured["frame_id"] = frame_id
        captured["pixel_sha256"] = hashlib.sha256(captured["rgb"].tobytes()).hexdigest()
        return captured, prediction

    def locate(self, captured, prediction, noun, *, cavity=False):
        chosen = select_unique(prediction["detections"], noun)
        if chosen is None:
            return None
        xy = chosen["anchor_xy"]
        if cavity:
            x1, y1, x2, y2 = chosen["bbox_xyxy"]
            xy = [(x1 + x2) / 2, (y1 + y2) / 2]
        point = world_point(captured, xy)
        return (
            None if point is None else {**chosen, "point_world_m": point.tolist(), "pixel_xy": xy}
        )


def containment_check(target, receptacle, *, gripper_open, eef_world_m, previous_point=None):
    if target is None or receptacle is None:
        return {"status": "unknown", "reason": "missing_or_ambiguous_detection"}
    if not gripper_open:
        return {"status": "fail", "reason": "gripper_not_released"}
    point = np.asarray(target["point_world_m"])
    box = np.asarray(receptacle["bbox_xyxy"])
    xy = np.asarray(target["anchor_xy"])
    margin = (box[2:] - box[:2]) * 0.1
    inside = bool(np.all(xy > box[:2] + margin) and np.all(xy < box[2:] - margin))
    distance = float(np.linalg.norm(point - eef_world_m))
    evidence = {
        "inside_eroded_bbox": inside,
        "eef_distance_m": distance,
        "confidence_is_calibrated": False,
        "source": "learned_detection_rgbd_geometry",
    }
    if not inside:
        return {"status": "fail", "reason": "target_outside_receptacle_image", **evidence}
    if distance <= 0.09 or previous_point is None:
        return {"status": "unknown", "reason": "need_retreat_and_temporal_confirmation", **evidence}
    jitter = float(np.linalg.norm(point - previous_point))
    evidence["temporal_surface_displacement_m"] = jitter
    if jitter > 0.015:
        return {"status": "unknown", "reason": "target_not_stable", **evidence}
    # Image overlap alone cannot certify 3D containment.
    return {"status": "unknown", "reason": "relation_requires_visual_confirmation", **evidence}
