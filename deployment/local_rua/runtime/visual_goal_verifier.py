import json
import re
import time
from pathlib import Path

import numpy as np
from onnx_locator import OnnxLocator
from PIL import Image
from visual_acceptance import world_point
from visual_requests import unavailable_part_result

ROOT = Path(__file__).absolute().parents[3]
ALIASES = {
    "alphabet soup can": "alphabet_soup",
    "alphabet soup": "alphabet_soup",
    "cream cheese box": "cream_cheese",
    "black bowl": "akita_black_bowl",
    "white mug": "porcelain_mug",
}
ATTRIBUTE_WORDS = {"blue", "red", "green", "yellow", "black", "white", "small", "large"}


def normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def resolve_class(value, names):
    key = normalize(value)
    alias = ALIASES.get(key)
    if alias in names:
        return alias
    matches = [name for name in names if normalize(name) == key]
    if len(matches) == 1:
        return matches[0]
    return None


def check_goal(goal, views, names, *, gripper_open):
    if goal.get("target_kind", "object") == "part":
        return unavailable_part_result(goal)
    target_class = resolve_class(goal["target"], names)
    declared_class = goal.get("detector_class")
    if declared_class and resolve_class(declared_class, names) != target_class:
        return {"status": "unknown", "reason": "declared_class_does_not_match_target"}
    reference_class = resolve_class(goal["reference"], names)
    if target_class is None or reference_class is None:
        return {
            "status": "unknown",
            "reason": "open_vocab_grounder_not_available",
            "route": "closed_set_miss",
        }
    for field, category_name in (
        ("appearance", target_class),
        ("reference_appearance", reference_class),
    ):
        words = set(normalize(goal[field]).split()) & ATTRIBUTE_WORDS
        if words - set(normalize(category_name).split()):
            return {
                "status": "unknown",
                "reason": "appearance_attribute_not_supported",
                "field": field,
            }
    relation = goal["relation"]
    if (
        "settled" in goal["completion_cue"].casefold()
        or "stable" in goal["completion_cue"].casefold()
    ):
        return {"status": "unknown", "reason": "temporal_stability_not_measured"}
    if relation not in {"inside", "left_of", "right_of", "above", "below"}:
        return {"status": "unknown", "reason": "relation_not_supported_by_geometry"}
    comparisons = []
    for view in views:
        if isinstance(view, dict):
            name, capture, detections = view["name"], view.get("capture"), view["detections"]
        else:
            name, capture, detections = view
        targets = [
            d for d in detections if d["category"] == target_class and d["confidence"] >= 0.35
        ]
        references = [
            d for d in detections if d["category"] == reference_class and d["confidence"] >= 0.35
        ]
        if len(targets) != 1 or len(references) != 1:
            continue
        target, reference = targets[0], references[0]
        a = np.asarray(target["bbox_xyxy"], dtype=float)
        b = np.asarray(reference["bbox_xyxy"], dtype=float)
        if relation == "inside":
            if capture is not None:
                points = [
                    world_point(capture, target["anchor_xy"]),
                    *(
                        world_point(capture, [x, y])
                        for x, y in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))
                    ),
                ]
                if any(point is None for point in points):
                    continue
                target_world = np.asarray(points[0])
                corners = np.asarray(points[1:])[:, :2]
                lower, upper = corners.min(axis=0), corners.max(axis=0)
                margin = (upper - lower) * 0.02
                passed = bool(
                    np.all(target_world[:2] >= lower + margin)
                    and np.all(target_world[:2] <= upper - margin)
                )
                geometry = {
                    "target_world_m": target_world.tolist(),
                    "reference_footprint_xy_m": [lower.tolist(), upper.tolist()],
                }
            else:
                margin = (b[2:] - b[:2]) * 0.02
                passed = bool(np.all(a[:2] >= b[:2] + margin) and np.all(a[2:] <= b[2:] - margin))
                geometry = {"source": "2d_bbox_only"}
        elif relation in {"left_of", "right_of", "above", "below"}:
            ac, bc = (a[:2] + a[2:]) / 2, (b[:2] + b[2:]) / 2
            passed = {
                "left_of": ac[0] < bc[0],
                "right_of": ac[0] > bc[0],
                "above": ac[1] < bc[1],
                "below": ac[1] > bc[1],
            }[relation]
        elif name == "agentview" and capture is not None:
            point_a = world_point(capture, target["anchor_xy"])
            point_b = world_point(capture, reference["anchor_xy"])
            if point_a is None or point_b is None:
                continue
            distance_xy = float(np.linalg.norm(np.asarray(point_a[:2]) - point_b[:2]))
            height = float(point_a[2] - point_b[2])
            passed = 0.005 <= height <= 0.20 and distance_xy <= 0.12
        else:
            continue
        comparisons.append(
            {
                "view": name,
                "relation_holds": passed,
                "target_bbox": a.tolist(),
                "reference_bbox": b.tolist(),
                **(geometry if relation == "inside" else {}),
            }
        )
    if not comparisons:
        return {"status": "unknown", "reason": "target_or_reference_not_uniquely_visible"}
    states = {item["relation_holds"] for item in comparisons}
    if len(states) > 1:
        return {
            "status": "unknown",
            "reason": "camera_relation_disagreement",
            "comparisons": comparisons,
        }
    relation_holds = states.pop()
    if relation_holds and "released" in goal["completion_cue"] and not gripper_open:
        return {"status": "fail", "reason": "gripper_not_open", "comparisons": comparisons}
    return {
        "status": "pass" if relation_holds else "fail",
        "reason": "detected_geometry_satisfies_goal"
        if relation_holds
        else "detected_geometry_violates_goal",
        "comparisons": comparisons,
        "evidence_source": "YOLO11s-seg-r2 category detection plus geometric relation",
    }


class VisualGoalVerifier:
    def __init__(self, out, ledger):
        profile = json.loads((ROOT / "deployment/hybrid/profile.json").read_text(encoding="utf-8"))
        self.out, self.ledger, self.index = Path(out), ledger, 0
        self.out.mkdir(parents=True, exist_ok=True)
        self.detector = OnnxLocator(
            ROOT / profile["locator_relative_to_project"],
            profile["locator_sha256"],
            ROOT / "runs/A_hybrid_20261204_ort_deps",
        )

    def verify(self, simulation, row):
        goal = row["acceptance_goal"]
        start = time.monotonic()
        if goal.get("target_kind", "object") == "part":
            result = unavailable_part_result(goal)
            result.update(
                goal=goal,
                images={},
                verifier="visual_capability_preflight",
                model_inference_performed=False,
                verify_wall_s=time.monotonic() - start,
            )
            self.save_result(result)
            return result
        capture = simulation.capture()
        observation = simulation.vla_observation()
        views = [
            ("agentview", capture, capture["rgb"]),
            ("wrist", None, observation["wrist_images"]),
        ]
        predictions = []
        for name, calibration, rgb in views:
            if rgb.shape[:2] != (640, 640):
                rgb = np.asarray(Image.fromarray(rgb).resize((640, 640)))
            request_id = f"goal_{self.index:04d}_{name}"
            submitted = time.monotonic()
            finding = self.detector.observe(np.ascontiguousarray(rgb), request_id, submitted)
            finished = time.monotonic()
            self.ledger.record_call(
                "vision",
                request_id=request_id,
                model="YOLO11s-seg-r2-ONNX-CPU",
                submitted_s=submitted,
                finished_s=finished,
                blocking_intervals_s=[(submitted, finished)],
                server_inference_s=finding["model_pipeline_s"],
                usage_applicable=False,
            )
            path = self.out / f"{request_id}.png"
            Image.fromarray(rgb).save(path)
            predictions.append(
                {
                    "name": name,
                    "capture": calibration,
                    "detections": finding["detections"],
                    "image": path.name,
                    "pixel_sha256": finding["pixel_sha256"],
                }
            )
        self.index += 1
        gripper = np.asarray(simulation.obs["robot0_gripper_qpos"], dtype=float)
        gripper_open = bool(np.min(np.abs(gripper)) > 0.025)
        result = check_goal(
            goal, predictions, self.detector.names.values(), gripper_open=gripper_open
        )
        result.update(
            goal=goal,
            gripper_open=gripper_open,
            images={
                view["name"]: {"file": view["image"], "pixel_sha256": view["pixel_sha256"]}
                for view in predictions
            },
            verifier="YOLO11s-seg-r2 plus geometric relation",
            verify_wall_s=time.monotonic() - start,
        )
        self.save_result(result)
        return result

    def save_result(self, result):
        with (self.out / "goal_checks.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
