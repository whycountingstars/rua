import unittest

from entity_plan import agent_route, parse_entities


class EntityTests(unittest.TestCase):
    def test_references_and_unknown_canonical_names(self):
        self.assertEqual(
            parse_entities('{"targets":["white_mug","yellow_and_white_mug"]}'),
            ["porcelain_mug", "white_yellow_mug"],
        )

    def test_duplicate_alias_rejected(self):
        with self.assertRaises(ValueError):
            parse_entities(dict(targets=["bowl", "black_bowl"]))

    def test_route_unknown_before_sequence(self):
        self.assertEqual(
            agent_route("put mugs in microwave and close it", ["white_yellow_mug"], []),
            "unsupported_target_fallback",
        )

    def test_stove_destination_does_not_change_pick_to_contact(self):
        self.assertEqual(
            agent_route("Put the bowl on the stove", ["akita_black_bowl"], ["akita_black_bowl"]),
            "approach_then_vla",
        )

    def test_spatial_requirement_kept_even_if_only_one_detected(self):
        self.assertEqual(
            agent_route("Pick bowl next to plate", ["akita_black_bowl"], ["akita_black_bowl"]),
            "resolve_instance_then_vla",
        )

    def test_model_cannot_return_route_or_state(self):
        for value in [dict(targets=[], route="direct_vla"), dict(targets=[], success=True)]:
            with self.assertRaises(ValueError):
                parse_entities(value)


if __name__ == "__main__":
    unittest.main()
