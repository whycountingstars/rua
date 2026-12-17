import unittest
from dataclasses import replace

import numpy as np
from agent_tools import AgentVlaDispatcher
from execution import consume_chunk
from occlusion import projected_gripper_overlap
from routing import HandoffRouter, Observation, RoutingConfig


def frame(index, **kwargs):
    defaults = dict(
        episode_id="ep",
        target_id="can",
        frame_id=index,
        captured_s=index * 0.1,
        now_s=index * 0.1 + 0.01,
        eef_world_m=(0.3, 0, 0.4),
        surface_world_m=(0, 0, 0.1),
        confidence=0.95,
        visible=True,
        unique_category=True,
        pixel_sha256="digest",
    )
    defaults.update(kwargs)
    return Observation(**defaults)


class RoutingTests(unittest.TestCase):
    def test_agent_rejects_event_relabelled_as_another_target(self):
        router = HandoffRouter("ep", "can")
        router.update(frame(1))
        event = router.update(frame(2, eef_world_m=(0, 0, 0.25)))
        calls = []
        dispatcher = AgentVlaDispatcher(calls.append, lambda: False, clock=lambda: 0.22)
        with self.assertRaises(ValueError):
            dispatcher.handle(dict(event, target_id="other"), router)
        self.assertEqual(calls, [])

    def test_late_or_cancelled_chunk_never_executes_and_partial_budget_stops(self):
        calls = []
        result = consume_chunk(np.zeros((5, 7)), calls.append, lambda: False)
        self.assertEqual(calls, [])
        self.assertEqual(result["discarded_actions"], 5)
        result = consume_chunk(np.zeros((5, 7)), calls.append, lambda: len(calls) < 2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["discarded_actions"], 3)

    def test_visible_near_target_notifies_agent_once_and_requires_ack(self):
        router = HandoffRouter("ep", "can")
        self.assertFalse(router.update(frame(1))["actionable"])
        approaching = router.update(frame(2))
        self.assertTrue(approaching["actionable"])
        self.assertLessEqual(
            np.linalg.norm(np.array(approaching["waypoint_world_m"]) - [0.3, 0, 0.4]), 0.080001
        )
        event = router.update(frame(3, eef_world_m=(0, 0, 0.26)))
        self.assertEqual(event["owner"], "agent")
        self.assertTrue(event["request_vla"])
        self.assertEqual(event["agent_action"], "call_vla")
        pending = router.update(frame(4, visible=False))
        self.assertFalse(pending["request_vla"])
        router.agent_started_vla(event["request_id"], 0.42)
        decision = router.update(frame(5, visible=False))
        self.assertEqual(decision["owner"], "vla")
        self.assertFalse(decision["request_vla"])
        router.agent_finished_vla(event["request_id"], False)
        self.assertEqual(router.stage, "REACQUIRE")

    def test_missing_far_target_does_not_imply_arm_occlusion(self):
        router = HandoffRouter("ep", "can")
        router.update(frame(1))
        router.update(frame(2))
        decision = router.update(
            frame(3, visible=False, arm_overlap=True, occlusion_evidence="visual_arm_mask_overlap")
        )
        self.assertFalse(decision["request_vla"])
        self.assertEqual(decision["stage"], "REACQUIRE")

    def test_near_lost_target_requires_recent_position_and_overlap_evidence(self):
        for evidence, overlap, time_gap, expected in [
            ("none", False, 0.1, False),
            ("unsupported_claim", True, 0.1, False),
            ("kinematic_projection_overlap", True, 0.1, True),
            ("visual_arm_mask_overlap", True, 2, False),
        ]:
            router = HandoffRouter("ep", "can")
            router.update(frame(1))
            router.update(frame(2))
            obs = frame(
                3,
                visible=False,
                surface_world_m=None,
                eef_world_m=(0, 0, 0.25),
                arm_overlap=overlap,
                occlusion_evidence=evidence,
                captured_s=0.2 + time_gap,
                now_s=0.21 + time_gap,
            )
            self.assertEqual(router.update(obs)["request_vla"], expected)

    def test_stale_ambiguous_wrong_target_and_discontinuous_points_rejected(self):
        router = HandoffRouter("ep", "can")
        self.assertEqual(router.update(frame(1, now_s=3))["reason"], "stale_observation")
        self.assertFalse(router.update(frame(2, unique_category=False))["actionable"])
        router.update(frame(3))
        self.assertFalse(router.update(frame(4, surface_world_m=(0.2, 0, 0.1)))["actionable"])
        with self.assertRaises(ValueError):
            router.update(replace(frame(5), target_id="other"))
        with self.assertRaises(ValueError):
            router.update(frame(4))

    def test_event_expiry_and_error_return_to_reacquire(self):
        router = HandoffRouter("ep", "can")
        router.update(frame(1))
        event = router.update(frame(2, eef_world_m=(0, 0, 0.25)))
        with self.assertRaises(ValueError):
            router.agent_started_vla(event["request_id"], 10)
        self.assertEqual(router.update(frame(30))["reason"], "handoff_event_expired")
        with self.assertRaises(ValueError):
            RoutingConfig(confirmations=1.5)

    def test_agent_executes_once_ignores_model_claimed_success(self):
        router = HandoffRouter("ep", "can")
        router.update(frame(1))
        event = router.update(frame(2, eef_world_m=(0, 0, 0.25)))
        calls = []
        dispatcher = AgentVlaDispatcher(
            lambda d: calls.append(d) or dict(success=True), lambda: False, clock=lambda: 0.22
        )
        receipt = dispatcher.handle(event, router)
        self.assertFalse(receipt["native_success"])
        self.assertEqual(router.stage, "REACQUIRE")
        self.assertTrue(dispatcher.handle(event, router)["duplicate"])
        self.assertEqual(len(calls), 1)

    def test_agent_vla_exception_resets_without_duplicate_retry(self):
        def failing(event):
            raise TimeoutError("test timeout")

        router = HandoffRouter("ep", "can")
        router.update(frame(1))
        event = router.update(frame(2, eef_world_m=(0, 0, 0.25)))
        dispatcher = AgentVlaDispatcher(failing, lambda: False, clock=lambda: 0.22)
        self.assertEqual(dispatcher.handle(event, router)["status"], "failed")
        self.assertEqual(router.stage, "REACQUIRE")

    def test_projected_gripper_proxy_is_not_visual_confirmation(self):
        k = np.array([[100, 0, 32], [0, 100, 32], [0, 0, 1]])
        evidence = projected_gripper_overlap([0, 0, 1], [0, 0, 0.8], k, np.eye(4), 64, 64)
        self.assertTrue(evidence["arm_overlap"])
        self.assertFalse(evidence["visual_occlusion_confirmed"])
        self.assertFalse(
            projected_gripper_overlap([0.5, 0, 1], [0, 0, 0.8], k, np.eye(4), 64, 64)["arm_overlap"]
        )


if __name__ == "__main__":
    unittest.main()
