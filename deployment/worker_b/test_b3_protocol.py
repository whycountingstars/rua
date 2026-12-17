import unittest

import numpy as np
from b3_protocol import parse_compact, score_point


class CompactContract(unittest.TestCase):
    def test_strict_bounds_and_no_silent_repair(self):
        self.assertEqual(parse_compact("V 0.25 1.000")["anchor_xy_norm"], [0.25, 1.0])
        for raw in [
            "V 1.1 0.2",
            "V -0.1 0",
            "V NaN 0",
            "```V 0.2 0.3```",
            "V 0.2 0.3 extra",
            "A because absent",
            "U 0 0",
        ]:
            with self.assertRaises(ValueError):
                parse_compact(raw)

    def test_mask_semantics_and_absent_abstention_distinct(self):
        mask = np.zeros((5, 5), dtype=bool)
        mask[1, 3] = True
        self.assertTrue(
            score_point(parse_compact("V 0.75 0.25"), dict(in_scene=True), mask)["anchor_on_target"]
        )
        self.assertFalse(
            score_point(parse_compact("V 0.25 0.75"), dict(in_scene=True), mask)["anchor_on_target"]
        )
        mask[:] = False
        self.assertTrue(
            score_point(parse_compact("A"), dict(in_scene=False), mask)["semantic_correct"]
        )
        self.assertFalse(
            score_point(parse_compact("U"), dict(in_scene=False), mask)["semantic_correct"]
        )
        self.assertFalse(
            score_point(parse_compact("A"), dict(in_scene=True), mask)["semantic_correct"]
        )
        self.assertTrue(
            score_point(parse_compact("U"), dict(in_scene=True), mask)["semantic_correct"]
        )


if __name__ == "__main__":
    unittest.main()
