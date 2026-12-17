import copy
import unittest

from entity_data import OBJECTS, TEMPLATES, generate, request


class EntityDataTests(unittest.TestCase):
    def test_splits_have_disjoint_object_phrases_and_templates(self):
        for a in OBJECTS:
            for b in OBJECTS:
                if a != b:
                    self.assertFalse(set(OBJECTS[a]) & set(OBJECTS[b]))
                    self.assertFalse({t[0] for t in TEMPLATES[a]} & {t[0] for t in TEMPLATES[b]})

    def test_targets_are_generated_from_moved_slots_only(self):
        rows = generate("test", 64)
        for row in rows:
            if row["template_id"] == "contact_only":
                self.assertEqual(row["targets"], [])
            elif row["template_id"] in {"both_then_close", "separate_pair"}:
                self.assertEqual(len(row["targets"]), 2)
            else:
                self.assertEqual(len(row["targets"]), 1)
            self.assertEqual(len(set(row["targets"])), len(row["targets"]))

    def test_mutating_teacher_cannot_change_model_request(self):
        row = generate("train", 1)[0]
        changed = copy.deepcopy(row)
        changed["targets"] = ["secret_target"]
        changed["messages"][2]["content"] = '{"targets":["secret_target"]}'
        changed["label_source"] = "teacher pose"
        self.assertEqual(request(row), request(changed))
        self.assertEqual([m["role"] for m in request(row)["body"]["messages"]], ["system", "user"])

    def test_generation_deterministic_and_no_duplicate_inputs(self):
        first = generate("train", 120)
        self.assertEqual(first, generate("train", 120))
        self.assertEqual(len(first), len({r["instruction"] for r in first}))


if __name__ == "__main__":
    unittest.main()
