import unittest

from matched_entry import placement_evidence


class PublicAPI:
    def __init__(self, position=(0.18, 0.0, 0.80), opened=True, **overrides):
        self.can = dict(
            is_can=1,
            found=1,
            position_world=list(position),
            height=0.115,
            radius=0.04,
            score=0.10,
            **overrides,
        )
        self.opened = opened
        self.observations = 0

    def observe(self):
        self.observations += 1
        return dict(ok=True, roles={"can": self.can})

    def gripper_state(self, arm):
        return dict(open=self.opened)

    def __getattr__(self, name):
        raise AssertionError("nonpublic_input_access:" + name)


class PlacementTests(unittest.TestCase):
    def test_goal_position_does_not_inherit_spawn_prior(self):
        api = PublicAPI()
        result = placement_evidence(api, 0.18, 0)
        self.assertEqual(result["state"], "pass")
        self.assertEqual(api.observations, 1)
        self.assertIn("not_full_pose_or_stability", result["scope"])

    def test_displacement_requires_repair(self):
        self.assertEqual(
            placement_evidence(PublicAPI((0.28, 0.08, 0.80)), 0.18, 0)["state"], "fail"
        )

    def test_held_can_does_not_pass(self):
        self.assertEqual(placement_evidence(PublicAPI(opened=False), 0.18, 0)["state"], "fail")

    def test_bad_geometry_is_unknown(self):
        for value in (float("nan"), float("inf"), None):
            api = PublicAPI()
            api.can["height"] = value
            self.assertEqual(placement_evidence(api, 0.18, 0)["state"], "unknown")
        self.assertEqual(
            placement_evidence(PublicAPI((float("nan"), 0, 0.8)), 0.18, 0)["state"], "unknown"
        )

    def test_wrong_shape_is_unknown(self):
        api = PublicAPI()
        api.can["radius"] = 0.12
        self.assertEqual(placement_evidence(api, 0.18, 0)["state"], "unknown")

    def test_missing_instance_does_not_reuse_past_pass(self):
        api = PublicAPI()
        self.assertEqual(placement_evidence(api, 0.18, 0)["state"], "pass")
        api.can["found"] = 0
        self.assertEqual(placement_evidence(api, 0.18, 0)["state"], "unknown")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(PlacementTests)
    )
    raise SystemExit(not result.wasSuccessful())
