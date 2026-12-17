import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    snapshot = args.out / "rgbd_source_at_audit.py"
    snapshot.write_bytes(args.source.read_bytes())
    spec = importlib.util.spec_from_file_location("rgbd_under_audit", snapshot)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    thresholds = dict(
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
    geometry = dict(depth=np.ones((640, 640)), intrinsic=np.eye(3), cam2world=np.eye(4))
    times = [0, 0.25, 0.5]
    checks = []

    def check(name, actual, expected):
        checks.append(dict(name=name, actual=actual, expected=expected, matches=actual == expected))

    point = module.depth_point(geometry, [12, 23], thresholds)
    check("pixel_xy_not_transposed", point.tolist(), [12, 23, 1])
    moved = {**geometry, "cam2world": np.eye(4)}
    moved["cam2world"][:3, 3] = [1, 2, 3]
    check(
        "camera_world_translation",
        module.depth_point(moved, [12, 23], thresholds).tolist(),
        [13, 25, 4],
    )
    check("pixel_outside", module.depth_point(geometry, [-1, 20], thresholds), None)
    check("patch_near_border", module.depth_point(geometry, [0, 20], thresholds), None)
    patch_geometry = {**geometry, "depth": geometry["depth"].copy()}
    patch_geometry["depth"][23, 12] = 2
    check("depth_discontinuity", module.depth_point(patch_geometry, [12, 23], thresholds), None)
    stable = np.zeros((3, 5, 3))
    check("stable_surface", module.motion_result(stable, times, thresholds)["status"], "pass")
    drift = stable.copy()
    drift[2, :, 0] = 0.03
    check("moving_surface", module.motion_result(drift, times, thresholds)["status"], "fail")
    for name, bad_times in (
        ("repeated_time", [0, 0, 1]),
        ("future_order", [0, 1, 0.5]),
        ("missing_time", [0, 1]),
    ):
        check(name, module.motion_result(stable, bad_times, thresholds)["status"], "unknown")
    for name, polygon in (
        ("none_polygon", None),
        ("noninteger_polygon", [[10.5, 10], [20, 10], [20, 20], [10, 20]]),
        ("self_crossing", [[10, 10], [20, 20], [10, 20], [20, 10]]),
        ("duplicate_vertex", [[10, 10], [20, 10], [20, 20], [10, 10]]),
    ):
        check(name, module.polygon_mask(polygon) is None, True)
    good_polygon = [[100, 100], [200, 100], [200, 200], [100, 200]]
    check("valid_polygon", module.polygon_mask(good_polygon) is not None, True)
    base = dict(identity="pass", relation="pass", released="pass")
    check("fuse_motion_unknown", module.fuse(base, dict(status="unknown")), "unknown")
    check(
        "fuse_part_unknown",
        module.fuse(base, dict(status="pass"), dict(status="unknown")),
        "unknown",
    )
    check("fuse_part_reject", module.fuse(base, dict(status="pass"), dict(status="fail")), "fail")
    check(
        "identity_unknown_gates_fail",
        module.fuse({**base, "identity": "unknown"}, dict(status="fail")),
        "unknown",
    )
    cases = []
    for name, xy in (
        ("point_inside_body", [150, 150]),
        ("point_outside_body_and_parent", [400, 400]),
        ("point_nan", [float("nan"), 150]),
        ("point_outside_image", [700, 150]),
    ):
        prediction = dict(
            parents=[dict(category="mug", confidence=0.99, bbox_xyxy=[100, 100, 200, 200])],
            parts=[dict(category="mug:handle", parent_bbox_xyxy=[100, 100, 200, 200], point_xy=xy)],
        )
        result = module.part_motion(
            [geometry] * 3, [good_polygon] * 3, [prediction] * 3, times, thresholds
        )
        cases.append(
            dict(
                name=name,
                point_xy=xy,
                result=result,
                point_in_predicted_parent=100 <= xy[0] <= 200 and 100 <= xy[1] <= 200,
            )
        )
    reference_row = dict(
        reference_surface_polygon=[[20, 20], [40, 20], [40, 40], [20, 40]],
        reference_complete=True,
        target_base_xy=[400, 400],
    )
    reference_result = module.reference_evidence(geometry, reference_row, thresholds)
    save(
        args.out / "review.json",
        dict(
            source_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
            checks=checks,
            expected_contract_checks_passed=all(c["matches"] for c in checks),
            part_spatial_membership_probes=cases,
            reference_same_height_far_xy_probe=reference_result,
            limitations=[
                "Synthetic calibration deliberately simple; no simulated or model-generated data.",
                "Reference height proximity does not certify support or horizontal overlap.",
                "Surface point samples do not rule out intermediate motion or object rotation.",
            ],
            model_calls=0,
            simulation_calls=0,
            gpu_calls=0,
        ),
    )
    print(
        json.dumps(
            dict(
                checks=len(checks),
                expected_checks_pass=all(c["matches"] for c in checks),
                part_probes=cases,
                reference_probe=reference_result,
            )
        )
    )


if __name__ == "__main__":
    main()
