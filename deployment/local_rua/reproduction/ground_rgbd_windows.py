import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).absolute().parents[3]
sys.path[:0] = [
    str(ROOT / "deployment/local_rua/runtime"),
    str(ROOT / "deployment/local_rua/evaluation"),
    str(ROOT / "deployment/local_rua/offline"),
]
from model_wait_ledger import ModelWaitLedger  # noqa: E402
from planner_client import PlannerClient  # noqa: E402
from visual_acceptance_binding import load_frame  # noqa: E402

PROMPT = """Locate visible physical surfaces for the named manipulation goals in three chronological
RGB images. The supplied desired goal does not imply the goal is achieved. Images are exactly
640 by 640. Coordinates are absolute integer pixels: x from left, y from top, range 0..639.
For each goal in each image draw a tight polygon INSIDE the visible opaque ceramic body of the
specified mug. Exclude the open mouth/interior, handle holes, robot, background, and occluded
parts. Do not hallucinate hidden object boundaries. Use 4 to 10 vertices in perimeter order.
For the reference_surface_polygon, annotate only visible supporting plate surface for on-plate
goals, or visible tabletop directly beside the caddy for right-of-caddy goals. Do not annotate
the reference's bounding box. If no adequate visible surface, use null.
target_base_xy is a point on the lowest visible solid body edge where the mug meets a support;
use null if hidden or airborne. reference_complete is true only if the entire named destination
region is visibly delimited. An invisible task-specific region must stay false.
If target identity cannot be established, target_body_polygon and target_base_xy must be null.
Return JSON only with exactly this schema, three frames, all goals in the supplied order:
{"frames":[{"index":0,"goals":[{"id":"g1","target_body_polygon":[[1,2],[3,4],[5,6],[7,8]],
"reference_surface_polygon":null,"target_base_xy":null,"reference_complete":false}]}]}.
Do not return verdicts or simulator identifiers. Do not infer future or unseen surfaces.
"""

THRESHOLDS = dict(
    min_polygon_area_px=20,
    mask_erosion_px=2,
    max_features=60,
    min_features=5,
    min_track_retention=0.5,
    lk_forward_backward_px=1.0,
    depth_patch_radius_px=1,
    max_depth_patch_span_m=0.02,
    max_surface_displacement_m=0.015,
    max_surface_speed_m_s=0.02,
    min_parent_confidence=0.35,
    min_parent_iou=0.25,
    min_parent_margin_iou=0.1,
    min_reference_points=20,
    max_reference_height_spread_m=0.01,
    max_base_plane_gap_m=0.02,
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def point(value):
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(type(v) is int and 0 <= v < 640 for v in value)
    )


def polygon(value):
    if value is None:
        return True
    if not isinstance(value, list) or not 4 <= len(value) <= 10 or not all(map(point, value)):
        return False
    p = np.asarray(value, dtype=float)
    area = abs(np.dot(p[:, 0], np.roll(p[:, 1], 1)) - np.dot(p[:, 1], np.roll(p[:, 0], 1))) / 2
    return len({tuple(row) for row in value}) == len(value) and area >= 20


def validate(value, goals):
    if not isinstance(value, dict) or set(value) != {"frames"}:
        raise ValueError("invalid_grounding_object")
    frames = value["frames"]
    if not isinstance(frames, list) or len(frames) != 3:
        raise ValueError("three_frames_required")
    for index, frame in enumerate(frames):
        if (
            not isinstance(frame, dict)
            or set(frame) != {"index", "goals"}
            or frame["index"] != index
        ):
            raise ValueError("invalid_frame_identity")
        rows = frame["goals"]
        if not isinstance(rows, list) or [r.get("id") for r in rows] != [g["id"] for g in goals]:
            raise ValueError("invalid_grounding_goal_ids")
        for row in rows:
            if set(row) != {
                "id",
                "target_body_polygon",
                "reference_surface_polygon",
                "target_base_xy",
                "reference_complete",
            }:
                raise ValueError("invalid_grounding_fields")
            if not polygon(row["target_body_polygon"]) or not polygon(
                row["reference_surface_polygon"]
            ):
                raise ValueError("invalid_polygon")
            if row["target_base_xy"] is not None and not point(row["target_base_xy"]):
                raise ValueError("invalid_base_point")
            if type(row["reference_complete"]) is not bool:
                raise ValueError("invalid_reference_complete")
            if row["target_body_polygon"] is None and row["target_base_xy"] is not None:
                raise ValueError("base_without_target_identity")
    return frames


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    previous = ROOT / "runs/A_repro_20261211_visual_baseline_v2"
    old = json.loads((previous / "plan.json").read_text("utf-8"))
    data = ROOT / "runs/A_visual_acceptance_20261211_composite_v1"
    source_predictions = ROOT / "runs/A_visual_acceptance_20261210_predictions_v1/predictions.jsonl"
    ledger = ModelWaitLedger(args.out / "model_wait.jsonl", episode_id=args.out.name)
    client = PlannerClient(args.out / "requests", ledger, max_calls=8, timeout_s=90)
    save(
        args.out / "plan.json",
        dict(
            schema="rua.rgbd_grounding.development.v1",
            previous_plan_sha256=sha(previous / "plan.json"),
            rgb_baseline_predictions_sha256=sha(previous / "predictions.json"),
            historical_predictions_sha256=sha(source_predictions),
            input_source_hashes=old["input_source_hashes"],
            calls=old["calls"],
            model=client.model,
            prompt=PROMPT,
            max_tokens=2200,
            max_calls=8,
            retries=0,
            thresholds=THRESHOLDS,
            scope="new_image_grounding_plus_depth_flow_surface_proxies_not_contact_certification",
            source_sha256=sha(Path(__file__)),
            temporal_sampling="same_three_past_frames_as_old_baseline_not_dense_11step_contact",
            ground_truth_read_by_predictor=False,
        ),
    )
    (args.out / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    outputs = []
    for call in old["calls"]:
        started = time.monotonic()
        output = dict(call_id=call["call_id"], case=call["case"], status="error", frames=None)
        try:
            images = [
                load_frame(data / call["case"], row, expected_sample_id=row["sample_id"])[0]
                for row in call["inputs"]
            ]
            answer = client.ask(
                PROMPT,
                json.dumps(dict(goals=call["goals"], frames=[0, 1, 2])),
                images,
                component="vision",
                max_tokens=2200,
            )
            output.update(status="ok", frames=validate(answer, call["goals"]))
        except Exception as exc:
            output.update(error_type=type(exc).__name__, error=str(exc))
        output["elapsed_s"] = time.monotonic() - started
        outputs.append(output)
        save(args.out / "groundings.json", outputs)
        print(json.dumps({k: v for k, v in output.items() if k != "frames"}), flush=True)
    save(
        args.out / "receipt.json",
        dict(
            requests=client.calls,
            accounting=ledger.summary(),
            source_inputs_unchanged=all(
                sha(ROOT / k) == v for k, v in old["input_source_hashes"].items()
            ),
            original_predictions_unchanged=sha(source_predictions)
            == json.loads((args.out / "plan.json").read_text())["historical_predictions_sha256"],
        ),
    )


if __name__ == "__main__":
    main()
