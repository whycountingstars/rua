import copy
import unittest

from packets import model_input, text_payload


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.views = [
            dict(
                camera="agentview",
                pixel_sha256="frame",
                detections=[
                    dict(
                        category="butter",
                        confidence=0.8,
                        bbox_xyxy=[1, 2, 3, 4],
                        anchor_xy=[2, 3],
                        target_id="butter_1",
                        gt_pose=[99, 99, 99],
                    )
                ],
                native_success=True,
                expected_routing="approach_then_vla",
                mask="secret.npz",
            )
        ]
        self.robot = dict(
            eef_pos_world_m=[0.1, 0.2, 0.3],
            eef_quat_xyzw=[0, 0, 0, 1],
            gripper_qpos=[0.04, 0.04],
            object_positions_world_m="secret",
            native_success=True,
        )

    def packet(self, views=None, robot=None):
        return model_input(
            "Pick the butter",
            ["butter"],
            self.views if views is None else views,
            self.robot if robot is None else robot,
        )

    def test_teacher_changes_cannot_change_input(self):
        views, robot = copy.deepcopy(self.views), copy.deepcopy(self.robot)
        views[0]["native_success"] = False
        views[0]["expected_routing"] = "wrong"
        views[0]["detections"][0]["gt_pose"] = [-99, 0, 0]
        robot["object_positions_world_m"] = "changed"
        robot["native_success"] = False
        self.assertEqual(self.packet(), self.packet(views, robot))

    def test_raw_detections_are_whitelisted(self):
        packet = self.packet()
        self.assertEqual(
            set(packet["observations"][0]["detections"][0]),
            {"category", "confidence", "bbox_xyxy", "anchor_xy"},
        )
        self.assertEqual(
            set(packet["robot_state"]), {"eef_pos_world_m", "eef_quat_xyzw", "gripper_qpos"}
        )

    def test_text_model_does_not_receive_pixel_hash_or_robot_state(self):
        request = text_payload(self.packet())
        self.assertNotIn("robot_state", request)
        self.assertEqual(set(request["observations"][0]), {"camera", "detections"})


if __name__ == "__main__":
    unittest.main()
