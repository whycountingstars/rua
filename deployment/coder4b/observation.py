"""Experimental read-only receipt: semantic pixel selection + deterministic geometry.

This does not turn a surface pixel into an object centre or a grasp proof.
No simulation object poses, contacts, masks or success labels are policy inputs.
"""

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FrameKey:
    episode: str
    index: int
    camera: str


def inverse_rotate_xyzw(delta, quat):
    q = np.asarray(quat, dtype=float)
    if q.shape != (4,) or not np.isfinite(q).all() or np.linalg.norm(q) < 1e-8:
        raise ValueError("Expected finite nonzero xyzw quaternion")
    q = q / np.linalg.norm(q)
    v, w = -q[:3], q[3]  # inverse rotation
    delta = np.asarray(delta, dtype=float)
    return delta + 2 * (w * np.cross(v, delta) + np.cross(v, np.cross(v, delta)))


def validate_selection(selection):
    required = {"target_id", "visibility", "bbox_xyxy_norm", "anchor_xy_norm"}
    if (
        set(selection) != required
        or not isinstance(selection["target_id"], str)
        or not selection["target_id"]
    ):
        raise ValueError("Expected exactly the four semantic selection fields")
    if selection["visibility"] not in {"visible", "occluded", "absent", "unknown"}:
        raise ValueError("Unknown visibility category")
    if selection["visibility"] != "visible":
        if selection["bbox_xyxy_norm"] is not None or selection["anchor_xy_norm"] is not None:
            raise ValueError("Nonvisible targets must carry null geometry")
        return
    box, point = selection["bbox_xyxy_norm"], selection["anchor_xy_norm"]
    if not isinstance(box, list) or len(box) != 4 or not isinstance(point, list) or len(point) != 2:
        raise ValueError("Expected normalized bbox and anchor")
    if any(
        type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 1
        for x in [*box, *point]
    ):
        raise ValueError("Nonfinite or out-of-range normalized coordinates")
    x0, y0, x1, y1 = box
    if not (x0 < x1 and y0 < y1 and x0 <= point[0] <= x1 and y0 <= point[1] <= y1):
        raise ValueError("Anchor outside box or inverted box")


def receipt(
    selection, frame, world_map, eef_pos, eef_quat, *, current_frame, captured_at=None, now=None
):
    validate_selection(selection)
    if frame != current_frame:
        raise ValueError(
            "Refuse to combine semantic selection, geometry or robot state from different frames"
        )
    points = np.asarray(world_map)
    if points.ndim != 3 or points.shape[2] != 3:
        raise ValueError("Expected HxWx3 aligned world map")
    eef_pos = np.asarray(eef_pos, dtype=float)
    if eef_pos.shape != (3,) or not np.isfinite(eef_pos).all():
        raise ValueError("Expected finite EEF xyz")
    if captured_at is not None and (
        not math.isfinite(captured_at) or now is None or now < captured_at
    ):
        raise ValueError("Invalid capture clock")
    out = dict(
        schema="rua.perception.v0",
        episode_id=frame.episode,
        frame_id=frame.index,
        camera=frame.camera,
        target_id=selection["target_id"],
        visibility=selection["visibility"],
        captured_at_unix_s=captured_at,
        age_ms=None if captured_at is None else round((now - captured_at) * 1000, 1),
        bbox_xyxy_norm=selection["bbox_xyxy_norm"],
        surface_point=None,
        relative_to_eef=None,
        temporal_state="unknown",
        task_complete="unknown",
        identity_verified=False,
        uncertainty_calibrated=False,
        freshness="offline_no_capture_clock" if captured_at is None else "timestamped",
        provenance={
            "identity": "fallible_4b_selection",
            "position": "aligned_depth_world_map",
            "relative": "inverse_eef_xyzw_rotation",
            "state": "not_implemented",
        },
        limitations=[
            "surface pixel is not object centre, contact point or support evidence",
            "bbox/anchor identity is unverified; background/occluder selection remains possible",
            "EEF frame axes require calibration before naming gripper left/right/up/down",
        ],
    )
    if selection["visibility"] != "visible":
        return out
    x, y = selection["anchor_xy_norm"]
    height, width = points.shape[:2]
    row, col = round(y * (height - 1)), round(x * (width - 1))
    xyz = points[row, col].astype(float)
    if not np.isfinite(xyz).all():
        out["limitations"].append("invalid_depth_at_selected_pixel")
        return out
    delta = xyz - eef_pos
    out["surface_point"] = dict(
        xyz_m=xyz.tolist(), coordinate_frame="libero_world", pixel_row_col=[row, col]
    )
    out["relative_to_eef"] = dict(
        delta_world_m=delta.tolist(),
        delta_eef_m=inverse_rotate_xyzw(delta, eef_quat).tolist(),
        eef_quaternion_convention="xyzw",
    )
    return out
