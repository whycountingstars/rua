import unittest

import numpy as np

from deployment.training.clean_predicted_crop_negatives import (
    negative_conflicts_with_visible_part,
)


class NegativeCropTests(unittest.TestCase):
    def test_inaccurate_parent_box_is_not_negative_if_crop_contains_part(self):
        part = np.zeros((100, 100), np.uint8)
        part[20:25, 30:35] = 1
        self.assertTrue(negative_conflicts_with_visible_part([25, 15, 40, 30], part))
        self.assertFalse(negative_conflicts_with_visible_part([70, 70, 90, 90], part))

    def test_expanded_margin_can_introduce_positive_pixels(self):
        part = np.zeros((30, 30), np.uint8)
        part[10, 9] = 1
        self.assertTrue(negative_conflicts_with_visible_part([10, 10, 20, 20], part))
        self.assertFalse(
            negative_conflicts_with_visible_part([10, 10, 20, 20], np.zeros_like(part))
        )


if __name__ == "__main__":
    unittest.main()
