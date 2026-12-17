import copy
import json
import unittest

from labels import TemporalLabeller


def truth(
    index,
    *,
    height=0.04,
    contact=False,
    support=True,
    relative=None,
    velocity=None,
    native_success=False,
):
    return dict(
        simulation_time_s=index * 0.05,
        object_position_world_m=[0, 0, height],
        relative_to_eef_m=[0, 0, -0.03] if relative is None else relative,
        object_linear_velocity_m_s=[0, 0, 0] if velocity is None else velocity,
        object_angular_velocity_rad_s=[0, 0, 0],
        left_finger_contact=contact,
        right_finger_contact=contact,
        support_contact=support,
        native_success=native_success,
    )


class TemporalLabelsTest(unittest.TestCase):
    def acquire(self, labeller):
        for i in range(8):
            labeller.update(truth(i))
        result = None
        for i in range(8, 14):
            result = labeller.update(truth(i, height=0.13, contact=True, support=False))
        self.assertEqual(result["state"], "held")
        return result

    def test_closed_gripper_or_single_frame_contact_is_not_held(self):
        model = TemporalLabeller()
        for i in range(8):
            model.update(truth(i))
        result = model.update(truth(8, contact=True, support=False, height=0.13))
        self.assertNotEqual(result["state"], "held")
        result = model.update(truth(9, support=False, height=0.13))
        self.assertFalse(result["evidence"]["seen_held"])
        self.assertNotIn("lost_grasp", result["events"])

    def test_supported_dual_contact_never_proves_lift(self):
        model = TemporalLabeller()
        for i in range(15):
            result = model.update(truth(i, contact=True, height=0.13))
            self.assertFalse(result["evidence"]["active_held"])

    def test_lift_loss_settle_and_native_success_are_separate(self):
        model = TemporalLabeller()
        self.acquire(model)
        events = []
        for i in range(14, 19):
            result = model.update(
                truth(i, height=0.09, support=False, relative=[0, 0, -0.10], velocity=[0, 0, -0.3])
            )
            events.extend(result["events"])
        self.assertIn("lost_grasp", events)
        for i in range(19, 28):
            result = model.update(truth(i, relative=[0, 0, -0.16]))
            events.extend(result["events"])
        self.assertEqual(result["state"], "settled")
        self.assertEqual(events.count("settled"), 1)
        self.assertFalse(result["native_success"])

    def test_unstable_relative_motion_prevents_held(self):
        model = TemporalLabeller()
        for i in range(8):
            model.update(truth(i))
        for i in range(8, 16):
            result = model.update(
                truth(
                    i, height=0.13, contact=True, support=False, relative=[0.04 * (i % 2), 0, -0.03]
                )
            )
            self.assertNotEqual(result["state"], "held")

    def test_wrong_time_and_nonfinite_truth_are_rejected(self):
        model = TemporalLabeller()
        model.update(truth(0))
        with self.assertRaises(ValueError):
            model.update(truth(0))
        with self.assertRaises(ValueError):
            model.update(truth(1, height=float("nan")))

    def test_state_depends_only_on_prefix_and_is_serializable(self):
        prefix = [truth(i) for i in range(8)]
        prefix += [truth(i, height=0.13, contact=True, support=False) for i in range(8, 14)]
        first, second = TemporalLabeller(), TemporalLabeller()
        predictions = [first.update(copy.deepcopy(t)) for t in prefix]
        repeated = [second.update(copy.deepcopy(t)) for t in prefix]
        self.assertEqual(predictions, repeated)
        json.dumps(predictions, allow_nan=False)
        first.update(truth(14, relative=[0, 0, -0.2], support=False))
        self.assertEqual(predictions, repeated)


if __name__ == "__main__":
    unittest.main()
