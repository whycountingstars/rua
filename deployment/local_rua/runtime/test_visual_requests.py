import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).absolute().parent))
sys.path.insert(0, str(Path(__file__).absolute().parents[2] / "hybrid"))

from visual_goal_verifier import VisualGoalVerifier, check_goal
from visual_requests import build_visual_request


def screen_goal():
    return {
        "target": "laptop",
        "target_kind": "part",
        "part": "screen upper edge",
        "detector_class": "laptop",
        "appearance": "laptop screen",
        "relation": "open",
        "reference": "laptop base",
        "reference_appearance": "keyboard base",
        "completion_cue": "screen opened to 150 degrees",
        "assertion": "The screen is opened to 150 degrees relative to the base.",
    }


class VisualRequestTests(unittest.TestCase):
    def test_edge_preserves_parent_part_and_object_coordinate_frame(self):
        request = build_visual_request(screen_goal())
        self.assertEqual(request["object_phrase"], "laptop")
        self.assertEqual(request["semantic_part"], "screen")
        self.assertEqual(request["geometric_region"], "upper_edge")
        self.assertEqual(request["region_coordinate_frame"], "object")
        self.assertIn("object_oriented_boundary", request["required_evidence"])

    def test_angle_assertion_is_not_measurement_evidence(self):
        request = build_visual_request(screen_goal())
        self.assertFalse(request["assertion_is_evidence"])
        self.assertIn("articulated_or_functional_state_measurement", request["required_evidence"])
        self.assertEqual(request["completion_cue"], "screen opened to 150 degrees")

    def test_high_confidence_parent_detection_cannot_verify_part(self):
        detection = dict(category="laptop", confidence=0.999, bbox_xyxy=[0, 0, 640, 640])
        result = check_goal(
            screen_goal(), [("main", None, [detection])], {"laptop"}, gripper_open=True
        )
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["route"], "needs_part_visual_backend")

    def test_unsupported_part_skips_capture_and_detector_but_logs_request(self):
        with tempfile.TemporaryDirectory() as directory:
            verifier = object.__new__(VisualGoalVerifier)
            verifier.out = Path(directory)
            simulation = SimpleNamespace(capture=lambda: self.fail("Capture is unnecessary"))
            verifier.detector = SimpleNamespace(
                observe=lambda *a: self.fail("Whole-object detection cannot resolve this part")
            )
            result = verifier.verify(simulation, {"acceptance_goal": screen_goal()})
            self.assertEqual(result["status"], "unknown")
            self.assertFalse(result["model_inference_performed"])
            saved = json.loads((verifier.out / "goal_checks.jsonl").read_text())
            self.assertEqual(saved, result)
            self.assertEqual(saved["images"], {})

    def test_unknown_part_is_preserved_without_invented_decomposition(self):
        request = build_visual_request({**screen_goal(), "part": "novel locking tab"})
        self.assertEqual(request["semantic_part"], "novel locking tab")
        self.assertIsNone(request["geometric_region"])

    def test_empty_part_and_part_on_whole_object_are_rejected(self):
        for update in ({"part": " "}, {"target_kind": "object"}, {"target_kind": "pixel"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                build_visual_request({**screen_goal(), **update})


if __name__ == "__main__":
    unittest.main()
