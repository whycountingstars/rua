import unittest

import numpy as np
from crossview_geometry import reproject_semantics


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.geometry = dict(intrinsic_K=np.eye(3), extrinsic_cam2world=np.eye(4))

    def test_identity_preserves_single_pixel_and_rejects_occluded_surface(self):
        labels = np.zeros((8, 10), np.uint8)
        labels[3, 7] = 4
        depth = np.ones(labels.shape)
        result = reproject_semantics(labels, depth, self.geometry, depth, self.geometry, 0.005)
        np.testing.assert_equal(result, labels)
        blocked = depth.copy()
        blocked[3, 7] = 0.5
        result = reproject_semantics(labels, blocked, self.geometry, depth, self.geometry, 0.005)
        self.assertEqual(int(result.sum()), 0)

    def test_translation_maps_target_pixel_to_correct_source_and_rejects_outside(self):
        labels = np.arange(20, dtype=np.uint8).reshape(4, 5)
        target = dict(intrinsic_K=np.eye(3), extrinsic_cam2world=np.eye(4))
        target["extrinsic_cam2world"][0, 3] = 1
        result = reproject_semantics(
            labels, np.ones((4, 5)), self.geometry, np.ones((4, 5)), target, 0.005
        )
        np.testing.assert_equal(result[:, :-1], labels[:, 1:])
        self.assertFalse(result[:, -1].any())

    def test_invalid_depth_and_mismatched_geometry_refuse(self):
        labels = np.ones((3, 4), np.uint8)
        depth = np.zeros((3, 4))
        result = reproject_semantics(labels, depth, self.geometry, depth, self.geometry, 0.005)
        self.assertFalse(result.any())
        with self.assertRaises(ValueError):
            reproject_semantics(labels, depth[:, :2], self.geometry, depth, self.geometry, 0.005)


if __name__ == "__main__":
    unittest.main()
