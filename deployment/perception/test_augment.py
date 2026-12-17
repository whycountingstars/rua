import unittest

import numpy as np
from augment import apply_variant, warp_array


class AlignedAugmentationTest(unittest.TestCase):
    def setUp(self):
        self.rgb = np.zeros((64, 64, 3), dtype=np.uint8)
        self.mask = np.zeros((64, 64), dtype=bool)
        self.mask[20:42, 24:40] = True
        self.rgb[self.mask] = [240, 80, 20]
        self.depth = np.full((64, 64), 2.0, dtype=np.float32)

    def test_full_occlusion_removes_all_target_evidence_and_invalidates_depth(self):
        rgb, depth, masks, _, operations = apply_variant(
            self.rgb, self.depth, {"milk_1": self.mask}, "full_occlusion", 64, 42
        )
        self.assertFalse(masks["milk_1"].any())
        x0, y0, x1, y1 = operations["occluder_xyxy"]
        self.assertTrue(np.isnan(depth[y0:y1, x0:x1]).all())
        np.testing.assert_array_equal(rgb[y0, x0], [69, 73, 78])

    def test_partial_occlusion_keeps_geometry_and_rgb_together(self):
        rgb, depth, masks, _, _ = apply_variant(
            self.rgb, self.depth, {"milk_1": self.mask}, "partial_occlusion", 64, 42
        )
        remaining = masks["milk_1"]
        self.assertGreater(remaining.sum(), 0)
        self.assertLess(remaining.sum(), self.mask.sum())
        self.assertTrue(np.isfinite(depth[remaining]).all())
        self.assertTrue((rgb[remaining][:, 0] > 150).all())

    def test_affine_and_mask_are_deterministic_and_outside_depth_is_unknown(self):
        first = apply_variant(self.rgb, self.depth, {"milk": self.mask}, "shift", 64, 42)
        second = apply_variant(self.rgb, self.depth, {"milk": self.mask}, "shift", 64, 42)
        np.testing.assert_array_equal(first[0], second[0])
        np.testing.assert_array_equal(first[2]["milk"], second[2]["milk"])
        self.assertTrue(np.isnan(first[1]).any())
        identity = warp_array(self.mask, 64, 1, 0, 0, mask=True)
        np.testing.assert_array_equal(identity, self.mask)


if __name__ == "__main__":
    unittest.main()
