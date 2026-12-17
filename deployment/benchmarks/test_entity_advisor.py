import unittest

from entity_advisor import InstructionEntityCache


class EntityCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = InstructionEntityCache("a" * 64, capacity=1)

    def add(self, instruction="Pick the butter and place it in the basket"):
        return self.cache.record(
            instruction, ["butter"], '{"targets":["butter"]}', instruction, "a" * 64
        )

    def test_visual_identity_and_completion_never_cached(self):
        value = self.add()
        self.assertFalse(value["actionable"])
        self.assertTrue(value["requires_current_visual_identity"])
        self.assertEqual(value["completion_state"], "unknown")
        self.assertNotIn("position", value)

    def test_instruction_model_and_vocabulary_changes_invalidate(self):
        instruction = "Pick the butter and place it in the basket"
        self.add(instruction)
        self.assertIsNotNone(self.cache.lookup(instruction, ["butter"]))
        self.assertIsNone(self.cache.lookup(instruction + " now", ["butter"]))
        self.assertIsNone(self.cache.lookup(instruction, ["butter", "milk"]))
        with self.assertRaises(ValueError):
            self.cache.record(
                instruction, ["butter"], '{"targets":["butter"]}', instruction, "b" * 64
            )

    def test_wrong_instruction_or_invalid_format_cannot_be_saved(self):
        for text, response, body in [
            ("a", "b", '{"targets":["butter"]}'),
            ("a", "a", '{"targets":["butter"],"success":true}'),
        ]:
            with self.assertRaises(ValueError):
                self.cache.record(text, ["butter"], body, response, "a" * 64)
            self.assertIsNone(self.cache.lookup(text, ["butter"]))

    def test_returned_values_cannot_mutate_cache(self):
        value = self.add()
        value["targets"].append("milk")
        stored = self.cache.lookup(value["instruction"], ["butter"])
        self.assertEqual(stored["targets"], ["butter"])

    def test_lru_is_bounded(self):
        self.add("Move butter")
        self.add("Relocate butter")
        self.assertIsNone(self.cache.lookup("Move butter", ["butter"]))
        self.assertIsNotNone(self.cache.lookup("Relocate butter", ["butter"]))

    def test_prompt_and_alias_contract_changes_invalidate_key(self):
        other = InstructionEntityCache("a" * 64, contract_sha256="b" * 64)
        self.assertNotEqual(
            self.cache.key("Move butter", ["butter"]), other.key("Move butter", ["butter"])
        )


if __name__ == "__main__":
    unittest.main()
