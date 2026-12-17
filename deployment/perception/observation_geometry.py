import math

import numpy as np


def make_observation(
    frame, prediction, depth_m, intrinsic, cam2world, eef_world, eef_rotation, now_s, max_age_s
):
    age = now_s - frame.captured_s
    if not math.isfinite(age) or not 0 <= age <= max_age_s:
        return dict(status="unknown", reason="stale", age_s=age, actionable=False)
    if prediction.get("pixel_sha256") != frame.pixel_sha256:
        raise ValueError("Prediction/depth frame mismatch")
    if prediction.get("target_id") != frame.target_id:
        raise ValueError("Target identity label mismatch")
    base = dict(
        target_id=frame.target_id,
        episode_id=frame.episode_id,
        camera=frame.camera,
        frame_id=frame.frame_id,
        pixel_sha256=frame.pixel_sha256,
        captured_s=frame.captured_s,
        age_s=age,
        identity_verified=False,
        actionable=False,
    )
    if prediction.get("visibility") != "visible":
        return dict(**base, status="unknown", reason="no_visible_target")
    anchor = prediction.get("anchor_xy_norm")
    if (
        not isinstance(anchor, (list, tuple))
        or len(anchor) != 2
        or not all(isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 1 for v in anchor)
    ):
        raise ValueError("Invalid normalized target point")
    depth = np.asarray(depth_m)
    if depth.ndim != 2:
        raise ValueError("Depth must be 2D")
    height, width = depth.shape
    x, y = anchor
    row, col = round(y * (height - 1)), round(x * (width - 1))
    z = float(depth[row, col])
    if not math.isfinite(z) or z <= 0:
        return dict(**base, status="unknown", reason="invalid_depth")
    k = np.asarray(intrinsic, dtype=float)
    extrinsic = np.asarray(cam2world, dtype=float)
    rotation = np.asarray(eef_rotation, dtype=float)
    eef = np.asarray(eef_world, dtype=float)
    if (
        k.shape != (3, 3)
        or extrinsic.shape != (4, 4)
        or rotation.shape != (3, 3)
        or eef.shape != (3,)
    ):
        raise ValueError("Invalid calibration/robot state dimensions")
    if not all(np.isfinite(a).all() for a in (k, extrinsic, rotation, eef)):
        raise ValueError("Nonfinite calibration/robot state")
    ray = np.linalg.solve(k, np.array([col, row, 1.0])) * z
    world = (extrinsic @ np.r_[ray, 1])[:3]
    relative = rotation.T @ (world - eef)
    return dict(
        **base,
        status="candidate_surface_point",
        surface_world_m=world.tolist(),
        relative_eef_m=relative.tolist(),
        source="same_frame_depth_at_model_anchor",
        temporal_state="unassessed",
        native_completion="unassessed",
    )
