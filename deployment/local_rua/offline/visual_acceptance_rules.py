import numpy as np


def project_point(geometry, xy):
    x, y = (int(round(value)) for value in xy)
    depth = geometry["depth"]
    if not (0 <= x < depth.shape[1] and 0 <= y < depth.shape[0]):
        return None
    z = float(depth[y, x])
    if not np.isfinite(z) or z <= 0:
        return None
    ray = np.linalg.solve(geometry["intrinsic"], [x, y, 1]) * z
    return (geometry["cam2world"] @ np.r_[ray, 1])[:3]


def frame_evidence(row, prediction, geometry, minimum=0.35):
    assert row["sample_id"] == prediction["sample_id"]
    assert row["pixel_sha256"] == prediction["pixel_sha256"]
    parents = [
        p for p in prediction["parents"] if p["category"] == "mug" and p["confidence"] >= minimum
    ]
    result = dict(
        sample_id=row["sample_id"],
        step=row["step"],
        parent_count=len(parents),
        parent_xy=None,
        parent_point=None,
        part_xy=None,
        part_point=None,
        gripper_open=min(abs(value) for value in row["gripper_qpos"]) > 0.025,
        eef_world_m=row["eef_world_m"],
    )
    if len(parents) != 1:
        return result
    parent = parents[0]
    box = np.asarray(parent["bbox_xyxy"])
    result["parent_xy"] = ((box[:2] + box[2:]) / 2).tolist()
    result["parent_point"] = project_point(geometry, result["parent_xy"])
    parts = [
        part
        for part in prediction["parts"]
        if part["category"] == "mug:handle"
        and np.allclose(part["parent_bbox_xyxy"], box, rtol=0, atol=0.01)
    ]
    if len(parts) == 1:
        result["part_xy"] = parts[0]["point_xy"]
        result["part_point"] = project_point(geometry, result["part_xy"])
    for key in ("parent_point", "part_point"):
        if result[key] is not None:
            result[key] = result[key].tolist()
    return result


def released_stationary_subcheck(window, *, with_part):
    if len(window) != 3 or [row["step"] for row in window] != list(
        range(window[-1]["step"] - 10, window[-1]["step"] + 1, 5)
    ):
        return dict(status="unknown", reason="insufficient_fixed_grid_history")
    if any(row["parent_count"] != 1 for row in window):
        return dict(status="unknown", reason="instance_ambiguous_or_missing")
    keys = ["parent_point"] + (["part_point"] if with_part else [])
    if any(row[key] is None for row in window for key in keys):
        return dict(status="unknown", reason="required_point_missing")
    displacements, clearances = {}, {}
    for key in keys:
        points = np.array([row[key] for row in window])
        displacements[key] = float(np.linalg.norm(points[:, None] - points[None, :], axis=2).max())
        clearances[key] = min(
            float(np.linalg.norm(np.asarray(row[key]) - row["eef_world_m"])) for row in window
        )
    stable = max(displacements.values()) <= 0.015
    clear = min(clearances.values()) >= 0.08
    open_gripper = all(row["gripper_open"] for row in window)
    return dict(
        status="pass" if stable and clear and open_gripper else "fail",
        reason="observed_stationary_open_and_clear"
        if stable and clear and open_gripper
        else "motion_or_closed_gripper_or_near_eef",
        displacements_m=displacements,
        eef_clearances_m=clearances,
        full_goal_status="unknown",
        full_goal_reason="reference_relation_and_color_identity_not_certified",
    )
