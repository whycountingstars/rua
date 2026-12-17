import unittest

import numpy as np
from async_latest import Frame
from observation_geometry import make_observation


class ObservationGeometryTest(unittest.TestCase):
    def test_point_projection_keeps_identity_and_task_state_unverified(self):
        frame = Frame("ep", "camera", 3, 10.0, "pixels", "can", None)
        pred = dict(
            pixel_sha256="pixels", target_id="can", visibility="visible", anchor_xy_norm=[0.5, 0.5]
        )
        result = make_observation(
            frame, pred, np.ones((3, 3)), np.eye(3), np.eye(4), [0, 0, 0], np.eye(3), 10.1, 0.2
        )
        np.testing.assert_allclose(result["surface_world_m"], [1, 1, 1])
        self.assertFalse(result["identity_verified"])
        self.assertFalse(result["actionable"])
        self.assertEqual(result["native_completion"], "unassessed")
        self.assertEqual(
            make_observation(
                frame, pred, np.ones((3, 3)), np.eye(3), np.eye(4), [0, 0, 0], np.eye(3), 11.0, 0.2
            )["status"],
            "unknown",
        )

    def test_wrong_frame_and_invalid_depth_are_rejected(self):
        frame = Frame("ep", "camera", 3, 10.0, "pixels", "can", None)
        pred = dict(
            pixel_sha256="pixels", target_id="can", visibility="visible", anchor_xy_norm=[0, 0]
        )
        with self.assertRaises(ValueError):
            make_observation(
                frame,
                {**pred, "pixel_sha256": "other"},
                np.ones((3, 3)),
                np.eye(3),
                np.eye(4),
                [0, 0, 0],
                np.eye(3),
                10.1,
                0.2,
            )
        result = make_observation(
            frame,
            pred,
            np.full((3, 3), np.nan),
            np.eye(3),
            np.eye(4),
            [0, 0, 0],
            np.eye(3),
            10.1,
            0.2,
        )
        self.assertEqual(result["reason"], "invalid_depth")


if __name__ == "__main__":
    unittest.main()
