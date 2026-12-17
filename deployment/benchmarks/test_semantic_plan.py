import copy
import json
import unittest

from semantic_plan import POLICY, build_jobs, compress


class CompressionTests(unittest.TestCase):
    def setUp(self):
        self.value = dict(
            instruction="move the bowl",
            supported_categories=["akita_black_bowl"],
            observations=[
                dict(
                    camera="agentview",
                    detections=[
                        dict(
                            category="akita_black_bowl",
                            confidence=0.987,
                            bbox_xyxy=[1.24, 2.51, 33.65, 42.3],
                            anchor_xy=[7, 8],
                        )
                    ],
                )
            ],
        )

    def test_compression_preserves_candidates_and_bounds(self):
        before = copy.deepcopy(self.value)
        after = compress(self.value)
        self.assertEqual(self.value, before)
        first, second = self.value["observations"][0], after["observations"][0]
        self.assertEqual(first["camera"], second["camera"])
        self.assertEqual(len(first["detections"]), len(second["detections"]))
        a, b = first["detections"][0], second["detections"][0]
        self.assertEqual(a["category"], b["category"])
        self.assertEqual(a["anchor_xy"], b["anchor_xy"])
        self.assertLessEqual(abs(a["confidence"] - b["confidence"]), 0.005)
        self.assertTrue(
            all(abs(x - y) <= 0.5 for x, y in zip(a["bbox_xyxy"], b["bbox_xyxy"], strict=True))
        )

    def test_full_vs_compressed_only_input_numbers_change(self):
        row = dict(packet_id="a", model_input={**self.value, "robot_state": {}})
        jobs = build_jobs([row], ["policy_full", "policy_compact_input"])
        self.assertEqual(jobs[0]["body"]["messages"][0], jobs[1]["body"]["messages"][0])
        self.assertEqual(jobs[0]["body"]["max_tokens"], jobs[1]["body"]["max_tokens"])
        self.assertLess(
            len(jobs[1]["body"]["messages"][1]["content"]),
            len(jobs[0]["body"]["messages"][1]["content"]),
        )
        self.assertEqual(
            json.loads(jobs[1]["body"]["messages"][1]["content"]), compress(self.value)
        )

    def test_all_conditions_use_only_json_empty_list(self):
        self.assertNotIn("none", POLICY)
        self.assertIn("targets: []", POLICY)
        self.assertNotIn("|", POLICY)


if __name__ == "__main__":
    unittest.main()
