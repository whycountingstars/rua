import unittest

import numpy as np
from reliability_acceptance import analyze
from reliability_prepare import scene_signature
from reliability_score import mask_anchor, score_frame, summarize


class ReliabilityTests(unittest.TestCase):
    def test_acceptance_rejects_omitted_or_duplicated_queries(self):
        manifest = [
            dict(
                frame_id="f",
                split="test",
                scene_signature="scene",
                instances=[dict(target="a", visible_pixels=1), dict(target="b", visible_pixels=1)],
            )
        ]
        first = dict(frame_id="f", target="a", hit=True, visible_pixels=1)
        for details in [[first], [first, first]]:
            with self.assertRaises(ValueError):
                analyze(details, manifest, {})

    def test_scene_goal_change_cannot_create_holdout(self):
        left = (
            "(problem table)\n(:language pick bowl)\n(:objects bowl_1 - bowl)\n"
            "(:obj_of_interest bowl_1)\n(:init (On bowl_1 table))\n(:goal (On bowl_1 plate))"
        )
        right = left.replace("pick bowl", "move bowl").replace(
            "(:goal (On bowl_1 plate))", "(:goal (In bowl_1 drawer))"
        )
        self.assertEqual(scene_signature(left), scene_signature(right))

    def test_hollow_mask_anchor_and_absent(self):
        mask = np.ones((11, 11), dtype=bool)
        mask[3:8, 3:8] = False
        x, y = mask_anchor(mask)
        self.assertTrue(mask[y, x])
        self.assertIsNone(mask_anchor(np.zeros((3, 3), dtype=bool)))

    def test_wrong_duplicate_identity_and_refusal_count(self):
        truth = np.zeros((12, 20), dtype=int)
        truth[3:8, 1:5] = 2
        truth[3:8, 13:17] = 1
        row = dict(
            frame_id="test",
            camera="agentview",
            split_group="held",
            instances=[
                dict(
                    target="bowl_1",
                    category="bowl",
                    mask_id=1,
                    visible_pixels=20,
                    bbox_xyxy=[13, 3, 17, 8],
                ),
                dict(
                    target="bowl_2",
                    category="bowl",
                    mask_id=2,
                    visible_pixels=20,
                    bbox_xyxy=[1, 3, 5, 8],
                ),
            ],
        )
        detections = [
            dict(category="bowl", confidence=0.9, bbox_xyxy=[1, 3, 5, 8], anchor_xy=[2, 5])
        ]
        details = score_frame(row, truth, detections, 0.5)
        self.assertEqual(details[0]["target"], "bowl_2")
        self.assertTrue(details[0]["hit"])
        summary = summarize(details)
        self.assertEqual(summary["visible_queries"], 2)
        self.assertEqual(summary["hits"], 1)
        self.assertEqual(summary["refused"], 1)
        self.assertEqual(summary["hit_rate"], 0.5)
        detections[0]["anchor_xy"] = [14, 5]
        self.assertFalse(score_frame(row, truth, detections, 0.5)[0]["hit"])


if __name__ == "__main__":
    unittest.main()
