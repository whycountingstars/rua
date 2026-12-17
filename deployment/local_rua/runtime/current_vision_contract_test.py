import json
import unittest
from pathlib import Path

from current_vision_episode import VisionBridge, select_target


class CurrentVisionContract(unittest.TestCase):
    def prediction(self):
        return {
            "parents": [{"category": "mug", "confidence": 0.95, "bbox_xyxy": [10, 20, 50, 80]}],
            "parts": [
                {
                    "category": "mug:handle",
                    "confidence": 0.9,
                    "parent_bbox_xyxy": [10, 20, 50, 80],
                    "point_xy": [13, 48],
                }
            ],
        }

    def test_colored_target_cannot_be_substituted_by_generic_class(self):
        chosen, reason = select_target(self.prediction(), "yellow and white mug")
        self.assertIsNone(chosen)
        self.assertEqual(reason, "appearance_or_instance_qualifier_not_certified")

    def test_multiple_parents_are_not_silently_disambiguated(self):
        data = self.prediction()
        data["parents"].append(dict(data["parents"][0], bbox_xyxy=[90, 20, 140, 80]))
        self.assertIsNone(select_target(data, "mug")[0])

    def test_low_parent_score_does_not_inherit_part_confidence(self):
        data = self.prediction()
        data["parents"][0]["confidence"] = 0.18
        data["parts"][0]["confidence"] = 0.999
        self.assertIsNone(select_target(data, "mug")[0])

    def test_part_must_belong_to_selected_predicted_parent(self):
        data = self.prediction()
        data["parts"][0]["parent_bbox_xyxy"] = [90, 20, 140, 80]
        chosen, _ = select_target(data, "mug")
        self.assertEqual(chosen["anchor_source"], "predicted_object_box_center")

    def test_presence_is_not_a_relation_acceptance(self):
        bridge = VisionBridge.__new__(VisionBridge)
        bridge.observe = lambda _: (None, dict(self.prediction(), observation_id="test"))
        finding = bridge.verify(None, {"acceptance_goal": {"relation": "on_top_of"}})
        self.assertEqual(finding["status"], "unknown")

    def test_recorded_simulation_queries_keep_truth_out_of_payload(self):
        root = Path(__file__).absolute().parents[3]
        base = root / "runs/A_current_vision_sim_20261209_v1"
        for folder in ["bottle_probe", "mugs_probe"]:
            rows = [
                json.loads(line)
                for line in (base / folder / "current_vision/observations.jsonl")
                .read_text()
                .splitlines()
            ]
            self.assertTrue(rows)
            for row in rows:
                self.assertEqual(len(row["pixel_sha256"]), 64)
                self.assertFalse(row["reliability_gate_passed"])
                self.assertNotIn("native_success", row)
                self.assertNotIn("ground_truth", row)


if __name__ == "__main__":
    unittest.main()
