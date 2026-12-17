import numpy as np


def projected_gripper_overlap(
    target_world_m, eef_world_m, intrinsic, cam2world, width, height, radius_m=0.055
):
    target = np.asarray(target_world_m, dtype=float)
    eef = np.asarray(eef_world_m, dtype=float)
    k = np.asarray(intrinsic, dtype=float)
    extrinsic = np.asarray(cam2world, dtype=float)
    if target.shape != (3,) or eef.shape != (3,) or k.shape != (3, 3) or extrinsic.shape != (4, 4):
        raise ValueError("Invalid camera/robot geometry")
    if not all(np.isfinite(v).all() for v in (target, eef, k, extrinsic)):
        raise ValueError("Nonfinite camera/robot geometry")
    if width < 2 or height < 2 or not 0 < radius_m <= 0.15:
        raise ValueError("Invalid resolution/gripper proxy radius")
    inverse = np.linalg.inv(extrinsic)
    target_cam = (inverse @ np.r_[target, 1])[:3]
    eef_cam = (inverse @ np.r_[eef, 1])[:3]
    base = dict(arm_overlap=False, evidence="none", visual_occlusion_confirmed=False)
    if target_cam[2] <= 0 or eef_cam[2] <= 0:
        return dict(**base, reason="behind_camera")
    target_pixel = (k @ target_cam)[:2] / target_cam[2]
    eef_pixel = (k @ eef_cam)[:2] / eef_cam[2]
    radius_pixels = max(abs(k[0, 0]), abs(k[1, 1])) * radius_m / eef_cam[2]
    in_frame = 0 <= target_pixel[0] < width and 0 <= target_pixel[1] < height
    overlap = bool(
        in_frame
        and eef_cam[2] < target_cam[2]
        and np.linalg.norm(target_pixel - eef_pixel) <= radius_pixels
    )
    return dict(
        arm_overlap=overlap,
        evidence="kinematic_projection_overlap" if overlap else "none",
        visual_occlusion_confirmed=False,
        target_projected_xy=target_pixel.tolist(),
        gripper_projected_xy=eef_pixel.tolist(),
        proxy_radius_pixels=float(radius_pixels),
        reason="calibrated_gripper_volume_proxy",
    )
