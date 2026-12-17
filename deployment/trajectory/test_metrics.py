import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

from metrics import evaluate, parse_answer, window_fingerprint

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import write_json  # noqa: E402


class TemporalMetricsTest(unittest.TestCase):
    def window(self, root):
        answer = dict(target_id="can", state="held", events=["lifted"])
        write_json(root / "label.json", dict(answer=answer))
        return dict(
            sample_id="sample",
            annotation="label.json",
            input=dict(
                target_id="can",
                frames=[dict(pixel_sha256="image", camera="agentview", relative_time_s=0)],
                robot_states=[
                    dict(
                        time_from_window_start_s=0,
                        eef_position_world_m=[0, 0, 0],
                        eef_quaternion_xyzw=[0, 0, 0, 1],
                        gripper_qpos=[0, 0],
                        preceding_action=[0] * 7,
                    )
                ],
            ),
        ), answer

    def test_false_alarms_and_missing_predictions_are_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window, answer = self.window(root)
            result = evaluate(root, [window], [])
            self.assertEqual(result["state_accuracy"], 0)
            self.assertEqual(result["events"]["lifted"]["fn"], 1)
            prediction = dict(
                sample_id="sample",
                input_sha256=window_fingerprint(window),
                answer={**answer, "events": ["lost_grasp"]},
            )
            result = evaluate(root, [window], [prediction])
            self.assertEqual(result["state_accuracy"], 1)
            self.assertEqual(result["events"]["lost_grasp"]["fp"], 1)
            self.assertEqual(result["events"]["lifted"]["fn"], 1)

    def test_wrong_identity_or_proprioception_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window, answer = self.window(root)
            prediction = dict(
                sample_id="sample",
                input_sha256=window_fingerprint(window),
                answer={**answer, "target_id": "other"},
            )
            self.assertEqual(evaluate(root, [window], [prediction])["state_accuracy"], 0)
            altered = copy.deepcopy(window)
            altered["input"]["robot_states"][0]["gripper_qpos"] = [0.04, -0.04]
            with self.assertRaises(ValueError):
                evaluate(root, [altered], [prediction])

    def test_strict_answer_rejects_unjustified_fields_and_markdown(self):
        valid = dict(target_id="can", state="held", events=[])
        for invalid in (
            {**valid, "native_success": True},
            {**valid, "state": "unknown", "events": ["lifted"]},
            {**valid, "events": ["lifted", "lifted"]},
            "~~~json" + json.dumps(valid) + "~~~",
        ):
            with self.assertRaises((ValueError, TypeError)):
                parse_answer(invalid)


if __name__ == "__main__":
    unittest.main()
