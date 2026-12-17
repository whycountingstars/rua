import copy
import unittest

import numpy as np
from visual_acceptance_rules import frame_evidence, released_stationary_subcheck


class EvidenceTests(unittest.TestCase):
    def window(self):
        return [
            dict(
                step=step,
                parent_count=1,
                parent_point=[0, 0, 1],
                part_point=[0.01, 0, 1],
                eef_world_m=[1, 1, 1],
                gripper_open=True,
            )
            for step in (0, 5, 10)
        ]

    def test_subcheck_never_certifies_full_goal(self):
        for with_part in (False, True):
            result = released_stationary_subcheck(self.window(), with_part=with_part)
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["full_goal_status"], "unknown")

    def test_motion_or_gripper_blocks(self):
        for key, value in (("parent_point", [0.1, 0, 1]), ("gripper_open", False)):
            window = self.window()
            window[-1][key] = value
            self.assertEqual(
                released_stationary_subcheck(window, with_part=False)["status"], "fail"
            )

    def test_missing_part_abstains(self):
        window = self.window()
        window[1]["part_point"] = None
        self.assertEqual(released_stationary_subcheck(window, with_part=True)["status"], "unknown")
        self.assertEqual(released_stationary_subcheck(window, with_part=False)["status"], "pass")

    def test_missing_identity_abstains(self):
        window = self.window()
        window[0]["parent_count"] = 2
        self.assertEqual(released_stationary_subcheck(window, with_part=False)["status"], "unknown")

    def test_fixed_history_and_no_future(self):
        window = self.window()
        original = copy.deepcopy(window)
        self.assertEqual(
            released_stationary_subcheck(window[:2], with_part=False)["status"], "unknown"
        )
        released_stationary_subcheck(window, with_part=True)
        self.assertEqual(window, original)
        window[-1]["step"] = 11
        self.assertEqual(released_stationary_subcheck(window, with_part=False)["status"], "unknown")

    def test_pixel_and_sample_binding(self):
        row = dict(sample_id="a", pixel_sha256="x")
        with self.assertRaises(AssertionError):
            frame_evidence(row, dict(sample_id="b", pixel_sha256="x"), {})
        with self.assertRaises(AssertionError):
            frame_evidence(row, dict(sample_id="a", pixel_sha256="y"), {})

    def test_unassociated_part_cannot_enter(self):
        row = dict(
            sample_id="a", pixel_sha256="x", step=0, gripper_qpos=[0.04], eef_world_m=[1, 1, 1]
        )
        prediction = dict(
            sample_id="a",
            pixel_sha256="x",
            parents=[dict(category="mug", confidence=1, bbox_xyxy=[0, 0, 2, 2])],
            parts=[dict(category="mug:handle", parent_bbox_xyxy=[3, 3, 4, 4], point_xy=[1, 1])],
        )
        geometry = dict(depth=np.ones((5, 5)), intrinsic=np.eye(3), cam2world=np.eye(4))
        result = frame_evidence(row, prediction, geometry)
        self.assertIsNotNone(result["parent_point"])
        self.assertIsNone(result["part_point"])


if __name__ == "__main__":
    unittest.main()
