import unittest

import numpy as np
from tracking import SparseTargetTracker


class SparseTrackingTest(unittest.TestCase):
    def texture(self):
        rng = np.random.default_rng(13)
        image = np.zeros((64, 64, 3), dtype=np.uint8)
        image[15:45, 15:45] = rng.integers(0, 255, (30, 30, 3), dtype=np.uint8)
        return image

    def test_observed_translation_and_identity_are_separate(self):
        image = self.texture()
        tracker = SparseTargetTracker()
        result = tracker.initialize(image, [30, 30], [15, 15, 45, 45], 0)
        self.assertEqual(result["status"], "initialized")
        moved = np.zeros_like(image)
        moved[:, 2:] = image[:, :-2]
        result = tracker.update(moved, 0.25)
        self.assertEqual(result["status"], "tracked")
        np.testing.assert_allclose(result["anchor_xy_px"], [32, 30], atol=0.5)
        self.assertFalse(result["identity_verified"])

    def test_no_texture_or_stale_observations_abstain(self):
        tracker = SparseTargetTracker()
        blank = np.zeros((64, 64, 3), dtype=np.uint8)
        self.assertEqual(
            tracker.initialize(blank, [30, 30], [15, 15, 45, 45], 0)["status"], "unknown"
        )
        self.assertEqual(tracker.update(blank, 0.25)["status"], "unknown")
        image = self.texture()
        tracker.initialize(image, [30, 30], [15, 15, 45, 45], 0)
        self.assertEqual(tracker.update(image, 1.0)["status"], "unknown")

    def test_clock_shape_and_invalid_coordinates_are_not_silently_reused(self):
        tracker = SparseTargetTracker()
        image = self.texture()
        with self.assertRaises(ValueError):
            tracker.initialize(image, [float("nan"), 30], [15, 15, 45, 45], 0)
        tracker.initialize(image, [30, 30], [15, 15, 45, 45], 0)
        for timestamp in (0, float("nan")):
            with self.assertRaises(ValueError):
                tracker.update(image, timestamp)
        result = tracker.update(np.zeros((32, 32, 3), dtype=np.uint8), 0.25)
        self.assertEqual(result["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
