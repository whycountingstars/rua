import itertools

import cv2
import numpy as np


def unknown(reason, **evidence):
    return dict(status="unknown", reason=reason, **evidence)


def polygon_mask(polygon, shape=(640, 640)):
    if polygon is None:
        return None
    points = np.asarray(polygon, dtype=float)
    if (
        points.ndim != 2
        or points.shape[1] != 2
        or not 4 <= len(points) <= 10
        or not np.isfinite(points).all()
        or not np.equal(points, np.rint(points)).all()
        or np.any(points < 0)
        or np.any(points[:, 0] >= shape[1])
        or np.any(points[:, 1] >= shape[0])
        or len(set(map(tuple, points))) != len(points)
    ):
        return None

    def cross(a, b, c):
        ab, ac = b - a, c - a
        return ab[0] * ac[1] - ab[1] * ac[0]

    for a, b in itertools.combinations(range(len(points)), 2):
        if b == a + 1 or (a == 0 and b == len(points) - 1):
            continue
        p, q = points[a], points[(a + 1) % len(points)]
        r, s = points[b], points[(b + 1) % len(points)]
        if cross(p, q, r) * cross(p, q, s) <= 0 and cross(r, s, p) * cross(r, s, q) <= 0:
            return None
    contour = points.astype(np.int32)
    if cv2.contourArea(contour) < 20:
        return None
    mask = np.zeros(shape, dtype=np.uint8)
    cv2.fillPoly(mask, [contour], 1)
    return mask


def depth_point(geometry, xy, thresholds):
    point = np.asarray(xy, dtype=float)
    if point.shape != (2,) or not np.isfinite(point).all():
        return None
    x, y = np.rint(point).astype(int)
    depth = geometry["depth"]
    r = thresholds["depth_patch_radius_px"]
    if x - r < 0 or y - r < 0 or x + r >= depth.shape[1] or y + r >= depth.shape[0]:
        return None
    patch = depth[y - r : y + r + 1, x - r : x + r + 1]
    if not np.isfinite(patch).all() or np.any(patch <= 0):
        return None
    if float(np.ptp(patch)) > thresholds["max_depth_patch_span_m"]:
        return None
    ray = np.linalg.solve(geometry["intrinsic"], [point[0], point[1], 1]) * np.median(patch)
    return (geometry["cam2world"] @ np.r_[ray, 1])[:3]


def motion_result(points, times, thresholds):
    points, times = np.asarray(points), np.asarray(times, dtype=float)
    if points.ndim == 2:
        points = points[:, None, :]
    if (
        points.ndim != 3
        or points.shape[0] != 3
        or points.shape[2] != 3
        or times.shape != (3,)
        or not np.isfinite(times).all()
        or not np.isfinite(points).all()
        or np.any(np.diff(times) <= 0)
        or points.shape[1] < 1
    ):
        return unknown("invalid_motion_window")
    displacements = np.max(
        np.stack(
            [np.linalg.norm(points[a] - points[b], axis=1) for a, b in [(0, 1), (0, 2), (1, 2)]]
        ),
        axis=0,
    )
    speeds = np.max(
        np.linalg.norm(np.diff(points, axis=0), axis=2) / np.diff(times)[:, None], axis=0
    )
    p90_motion, p90_speed = float(np.quantile(displacements, 0.9)), float(np.quantile(speeds, 0.9))
    return dict(
        status="pass"
        if p90_motion <= thresholds["max_surface_displacement_m"]
        and p90_speed <= thresholds["max_surface_speed_m_s"]
        else "fail",
        reason="sampled_surface_motion_proxy",
        displacement_p90_m=p90_motion,
        speed_p90_m_s=p90_speed,
        observed_times_s=times.tolist(),
        observations=3,
        intermediate_motion_and_contact_observed=False,
        object_rotation_certified=False,
    )


def body_motion(rgbs, geometries, polygons, times, thresholds):
    masks = [polygon_mask(p) for p in polygons]
    if any(mask is None for mask in masks):
        return unknown("target_polygon_unavailable_or_invalid")
    radius = thresholds["mask_erosion_px"]
    masks = [cv2.erode(mask, np.ones((2 * radius + 1,) * 2, np.uint8)) for mask in masks]
    grayscale = [cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) for rgb in rgbs]
    features = cv2.goodFeaturesToTrack(
        grayscale[0], thresholds["max_features"], 0.01, 4, mask=masks[0], blockSize=3
    )
    if features is None or len(features) < thresholds["min_features"]:
        return unknown("insufficient_visible_body_texture")
    initial_count = len(features)
    tracks = [features.reshape(-1, 2)]
    valid = np.ones(initial_count, bool)
    for index in [1, 2]:
        forward, status, _ = cv2.calcOpticalFlowPyrLK(
            grayscale[index - 1],
            grayscale[index],
            tracks[-1].astype(np.float32)[:, None],
            None,
            winSize=(15, 15),
            maxLevel=2,
        )
        if forward is None:
            return unknown("optical_flow_unavailable")
        backward, back_status, _ = cv2.calcOpticalFlowPyrLK(
            grayscale[index], grayscale[index - 1], forward, None, winSize=(15, 15), maxLevel=2
        )
        if backward is None:
            return unknown("backward_flow_unavailable")
        forward, backward = forward.reshape(-1, 2), backward.reshape(-1, 2)
        valid &= status.ravel().astype(bool) & back_status.ravel().astype(bool)
        valid &= np.isfinite(forward).all(axis=1) & np.isfinite(backward).all(axis=1)
        valid &= (
            np.linalg.norm(backward - tracks[-1], axis=1) <= thresholds["lk_forward_backward_px"]
        )
        inside = np.zeros(initial_count, bool)
        for item, xy in enumerate(forward):
            if np.isfinite(xy).all():
                x, y = np.rint(xy).astype(int)
                inside[item] = 0 <= x < 640 and 0 <= y < 640 and bool(masks[index][y, x])
        valid &= inside
        tracks.append(forward)
    world, pixels = [], []
    for index in np.flatnonzero(valid):
        locations = [
            depth_point(g, track[index], thresholds)
            for g, track in zip(geometries, tracks, strict=True)
        ]
        if all(p is not None for p in locations):
            world.append(locations)
            pixels.append([track[index].tolist() for track in tracks])
    count = len(world)
    evidence = dict(initial_features=initial_count, retained_features=count, tracked_pixels=pixels)
    if (
        count < thresholds["min_features"]
        or count / initial_count < thresholds["min_track_retention"]
    ):
        return unknown("insufficient_consistent_rgbd_tracks", **evidence)
    result = motion_result(np.transpose(world, (1, 0, 2)), times, thresholds)
    return dict(**result, **evidence)


def box_iou(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    intersection = np.prod(np.maximum(np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2]), 0))
    union = np.prod(a[2:] - a[:2]) + np.prod(b[2:] - b[:2]) - intersection
    return float(intersection / union) if union > 0 else 0.0


def part_motion(geometries, polygons, predictions, times, thresholds):
    points, records = [], []
    for geometry, polygon, prediction in zip(geometries, polygons, predictions, strict=True):
        if polygon_mask(polygon) is None:
            return unknown("part_parent_identity_polygon_unavailable")
        p = np.asarray(polygon)
        box = np.r_[p.min(axis=0), p.max(axis=0)]
        candidates = sorted(
            [
                (box_iou(box, row["bbox_xyxy"]), row)
                for row in prediction["parents"]
                if row["category"] == "mug"
                and row["confidence"] >= thresholds["min_parent_confidence"]
            ],
            key=lambda pair: pair[0],
            reverse=True,
        )
        if not candidates or candidates[0][0] < thresholds["min_parent_iou"]:
            return unknown("part_parent_not_matched")
        if (
            len(candidates) > 1
            and candidates[0][0] - candidates[1][0] < thresholds["min_parent_margin_iou"]
        ):
            return unknown("part_parent_association_ambiguous")
        parent = candidates[0][1]
        parts = [
            row
            for row in prediction["parts"]
            if row["category"] == "mug:handle"
            and np.allclose(row["parent_bbox_xyxy"], parent["bbox_xyxy"], rtol=0, atol=0.01)
        ]
        if len(parts) != 1:
            return unknown("unique_handle_point_unavailable")
        xy = np.asarray(parts[0]["point_xy"], dtype=float)
        parent_box = np.asarray(parent["bbox_xyxy"], dtype=float)
        if (
            xy.shape != (2,)
            or not np.isfinite(xy).all()
            or np.any(xy < 0)
            or np.any(xy >= 640)
            or np.any(xy < parent_box[:2])
            or np.any(xy > parent_box[2:])
        ):
            return unknown("part_point_outside_matched_parent")
        point = depth_point(geometry, parts[0]["point_xy"], thresholds)
        if point is None:
            return unknown("part_depth_unreliable")
        points.append(point)
        records.append(
            dict(
                point_xy=parts[0]["point_xy"], parent_bbox=parent["bbox_xyxy"], iou=candidates[0][0]
            )
        )
    return dict(
        **motion_result(points, times, thresholds),
        points=records,
        measurements="unvalidated_handle_surface_proxy",
    )


def reference_evidence(geometry, row, thresholds):
    mask = polygon_mask(row["reference_surface_polygon"])
    if mask is None:
        return unknown("reference_surface_unavailable", support_certified=False)
    ys, xs = np.nonzero(mask)
    locations = [
        depth_point(geometry, [int(x), int(y)], thresholds)
        for x, y in zip(xs[::8], ys[::8], strict=True)
    ]
    world = np.asarray([p for p in locations if p is not None])
    if len(world) < thresholds["min_reference_points"]:
        return unknown("insufficient_reference_depth", support_certified=False)
    height_spread = float(np.quantile(world[:, 2], 0.95) - np.quantile(world[:, 2], 0.05))
    evidence = dict(
        reference_surface_points=len(world),
        reference_height_m=float(np.median(world[:, 2])),
        reference_height_spread_m=height_spread,
        reference_complete=row["reference_complete"],
        support_certified=False,
        physical_contact_measured=False,
    )
    if height_spread > thresholds["max_reference_height_spread_m"]:
        return unknown("reference_not_a_single_horizontal_surface", **evidence)
    if row["target_base_xy"] is None:
        return unknown("target_base_not_visible", **evidence)
    base = depth_point(geometry, row["target_base_xy"], thresholds)
    if base is None:
        return unknown("base_depth_unreliable", **evidence)
    gap = float(base[2] - np.median(world[:, 2]))
    evidence["visible_base_plane_gap_m"] = gap
    if not row["reference_complete"]:
        return unknown("destination_extent_not_certified", **evidence)
    return dict(
        status="pass" if abs(gap) <= thresholds["max_base_plane_gap_m"] else "fail",
        reason="visible_surface_height_proximity_only",
        **evidence,
    )


def fuse(base, motion, extra=None):
    values = [base["identity"], base["relation"], base["released"], motion["status"]]
    if extra is not None:
        values.append(extra["status"])
    if base["identity"] == "unknown":
        return "unknown"
    if "fail" in values:
        return "fail"
    return "pass" if all(value == "pass" for value in values) else "unknown"
