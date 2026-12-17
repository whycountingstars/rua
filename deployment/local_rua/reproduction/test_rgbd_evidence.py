import copy
import unittest

import numpy as np
from ground_rgbd_windows import THRESHOLDS
from rgbd_evidence import (
    body_motion,
    depth_point,
    fuse,
    motion_result,
    part_motion,
    polygon_mask,
    reference_evidence,
)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.geometry = dict(
            depth=np.ones((640, 640)),
            intrinsic=np.array([[500, 0, 320], [0, 500, 320], [0, 0, 1]], float),
            cam2world=np.eye(4),
        )
        self.polygon = [[200, 200], [440, 200], [440, 440], [200, 440]]

    def test_backprojection_and_no_boundary_clipping(self):
        np.testing.assert_allclose(depth_point(self.geometry, [320, 320], THRESHOLDS), [0, 0, 1])
        for xy in [[-1, 320], [640, 320], [0, 0], [float("nan"), 10]]:
            self.assertIsNone(depth_point(self.geometry, xy, THRESHOLDS))

    def test_discontinuous_and_invalid_depth_refused(self):
        for value in [0, -1, float("nan"), 2]:
            geometry = copy.deepcopy(self.geometry)
            geometry["depth"][320, 320] = value
            self.assertIsNone(depth_point(geometry, [320, 320], THRESHOLDS))

    def test_polygons_do_not_turn_invalid_coordinates_into_pixels(self):
        self.assertIsNotNone(polygon_mask(self.polygon))
        for polygon in [
            None,
            [[0, 0]] * 4,
            [[10, 10], [30, 30], [10, 30], [30, 10]],
            [[0, 0], [640, 0], [640, 10], [0, 10]],
            [[0.5, 0], [10, 0], [10, 10], [0, 10]],
        ]:
            self.assertIsNone(polygon_mask(polygon))

    def test_motion_uses_seconds_and_does_not_hide_speed(self):
        points = np.array([[0, 0, 1], [0.01, 0, 1], [0.01, 0, 1]])
        result = motion_result(points, [0, 0.25, 0.5], THRESHOLDS)
        self.assertEqual(result["status"], "fail")
        self.assertAlmostEqual(result["displacement_p90_m"], 0.01)
        self.assertAlmostEqual(result["speed_p90_m_s"], 0.04)

    def test_stationary_surface_is_not_whole_object_rotation(self):
        result = motion_result(np.array([[0, 0, 1]] * 3), [0, 0.25, 0.5], THRESHOLDS)
        self.assertEqual(result["status"], "pass")
        self.assertFalse(result["object_rotation_certified"])
        self.assertFalse(result["intermediate_motion_and_contact_observed"])

    def test_missing_or_noncausal_time_unknown(self):
        points = np.array([[0, 0, 1]] * 3)
        for times in [[0, 0, 1], [1, 0, 2], [0, 1], [0, float("nan"), 2]]:
            self.assertEqual(motion_result(points, times, THRESHOLDS)["status"], "unknown")

    def test_absence_of_texture_is_not_stability(self):
        image = np.zeros((640, 640, 3), np.uint8)
        result = body_motion(
            [image] * 3, [self.geometry] * 3, [self.polygon] * 3, [0, 0.25, 0.5], THRESHOLDS
        )
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["reason"], "insufficient_visible_body_texture")

    def test_static_textured_depth_tracks_are_measured(self):
        generator = np.random.default_rng(1)
        image = generator.integers(0, 256, (640, 640, 3), np.uint8)
        result = body_motion(
            [image] * 3, [self.geometry] * 3, [self.polygon] * 3, [0, 0.25, 0.5], THRESHOLDS
        )
        self.assertEqual(result["status"], "pass")
        self.assertGreaterEqual(result["retained_features"], 5)

    def test_reference_height_proximity_does_not_certify_contact(self):
        row = dict(
            reference_surface_polygon=self.polygon,
            target_base_xy=[320, 320],
            reference_complete=True,
        )
        result = reference_evidence(self.geometry, row, THRESHOLDS)
        self.assertEqual(result["status"], "pass")
        self.assertFalse(result["support_certified"])
        row["reference_complete"] = False
        self.assertEqual(reference_evidence(self.geometry, row, THRESHOLDS)["status"], "unknown")

    def test_unknown_identity_blocks_point_stability(self):
        base = dict(identity="unknown", relation="pass", released="pass")
        self.assertEqual(fuse(base, dict(status="pass")), "unknown")
        base["identity"] = "pass"
        self.assertEqual(fuse(base, dict(status="pass")), "pass")
        self.assertEqual(fuse(base, dict(status="pass"), dict(status="unknown")), "unknown")
        base["released"] = "fail"
        self.assertEqual(fuse(base, dict(status="unknown"), dict(status="pass")), "fail")

    def test_part_point_must_be_in_its_predicted_parent(self):
        prediction = dict(
            parents=[dict(category="mug", confidence=0.9, bbox_xyxy=[200, 200, 440, 440])],
            parts=[
                dict(
                    category="mug:handle",
                    parent_bbox_xyxy=[200, 200, 440, 440],
                    point_xy=[500, 500],
                )
            ],
        )
        result = part_motion(
            [self.geometry] * 3, [self.polygon] * 3, [prediction] * 3, [0, 0.25, 0.5], THRESHOLDS
        )
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["reason"], "part_point_outside_matched_parent")
        for xy in [[float("nan"), 300], [640, 300], [-1, 300]]:
            prediction["parts"][0]["point_xy"] = xy
            self.assertEqual(
                part_motion(
                    [self.geometry] * 3,
                    [self.polygon] * 3,
                    [prediction] * 3,
                    [0, 0.25, 0.5],
                    THRESHOLDS,
                )["status"],
                "unknown",
            )


if __name__ == "__main__":
    unittest.main()
