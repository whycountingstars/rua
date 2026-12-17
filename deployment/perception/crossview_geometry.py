import numpy as np


def reproject_semantics(
    source_labels, source_depth, source_geometry, target_depth, target_geometry, depth_tolerance_m
):
    source_labels = np.asarray(source_labels)
    source_depth = np.asarray(source_depth)
    target_depth = np.asarray(target_depth)
    if source_labels.shape != source_depth.shape or target_depth.ndim != 2:
        raise ValueError("Depth/label dimensions mismatch")
    if not 0 < depth_tolerance_m <= 0.1:
        raise ValueError("Invalid depth tolerance")
    h, w = target_depth.shape
    ys, xs = np.indices((h, w))
    rays = np.stack((xs, ys, np.ones((h, w))), axis=0).reshape(3, -1)
    target_k = np.asarray(target_geometry["intrinsic_K"], dtype=float)
    source_k = np.asarray(source_geometry["intrinsic_K"], dtype=float)
    target_to_world = np.asarray(target_geometry["extrinsic_cam2world"], dtype=float)
    source_to_world = np.asarray(source_geometry["extrinsic_cam2world"], dtype=float)
    xyz_target = (np.linalg.inv(target_k) @ rays) * target_depth.reshape(1, -1)
    transform = np.linalg.inv(source_to_world) @ target_to_world
    xyz_source = transform[:3, :3] @ xyz_target + transform[:3, 3:4]
    projected = source_k @ xyz_source
    z = xyz_source[2]
    valid = (
        np.isfinite(z) & (z > 0) & np.isfinite(target_depth.ravel()) & (target_depth.ravel() > 0)
    )
    safe_z = np.where(valid, projected[2], 1)
    u = np.rint(projected[0] / safe_z).astype(np.int64)
    v = np.rint(projected[1] / safe_z).astype(np.int64)
    valid &= (u >= 0) & (u < source_labels.shape[1]) & (v >= 0) & (v < source_labels.shape[0])
    indexes = np.flatnonzero(valid)
    sampled_depth = source_depth[v[indexes], u[indexes]]
    indexes = indexes[
        np.isfinite(sampled_depth) & (np.abs(sampled_depth - z[indexes]) <= depth_tolerance_m)
    ]
    output = np.zeros((h * w,), dtype=source_labels.dtype)
    output[indexes] = source_labels[v[indexes], u[indexes]]
    return output.reshape(h, w)
