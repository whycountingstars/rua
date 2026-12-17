import unittest

from rule_baseline import route_instruction


class RuleTests(unittest.TestCase):
    def test_destination_is_not_moved_target(self):
        self.assertEqual(
            route_instruction("Pick the milk and place it in the basket", ["milk", "basket"]),
            dict(route="approach_then_vla", targets=["milk"]),
        )

    def test_unknown_target_is_kept(self):
        self.assertEqual(
            route_instruction("Pick the toy and place it in the basket", ["milk"]),
            dict(route="unsupported_target_fallback", targets=["toy"]),
        )

    def test_multiple_objects_not_collapsed(self):
        self.assertEqual(
            route_instruction(
                "put both the cream cheese box and the butter in the basket",
                ["cream_cheese", "butter"],
            ),
            dict(route="plan_sequence", targets=["cream_cheese", "butter"]),
        )

    def test_spatial_and_multistep_refused(self):
        for text in [
            "Pick the bowl next to the plate and place it on the plate",
            "turn on the stove and put the moka pot on it",
            "Pick the milk and place it in the basket and close the drawer",
        ]:
            self.assertIsNone(route_instruction(text, ["milk"]))


if __name__ == "__main__":
    unittest.main()
