import copy
import unittest

from entity_data import request
from entity_roles import CHALLENGES, POOLS, generate


class RoleDataTests(unittest.TestCase):
    def test_splits_and_target_roles(self):
        splits = {s: generate(s, n) for s, n in [("train", 200), ("validation", 32), ("test", 64)]}
        for split, rows in splits.items():
            self.assertEqual(len(rows), len({r["instruction"] for r in rows}))
            for row in rows:
                family = row["family"]
                count = (
                    2 if family in ["assemble", "two_stage"] else 0 if family == "contact" else 1
                )
                self.assertEqual(len(row["targets"]), count)
                if family == "assemble":
                    self.assertIn(row["targets"][0].replace("_", " "), POOLS[split]["frames"])
                    self.assertIn(row["targets"][1].replace("_", " "), POOLS[split]["tools"])
                if family == "hang":
                    self.assertIn(row["targets"][0].replace("_", " "), POOLS[split]["tools"])
            for other in splits:
                if split != other:
                    self.assertFalse(
                        {r["instruction"] for r in rows} & {r["instruction"] for r in splits[other]}
                    )

    def test_labels_do_not_enter_request(self):
        row = generate("test", 3)[2]
        changed = copy.deepcopy(row)
        changed["targets"] = ["hidden_teacher"]
        changed["messages"][-1]["content"] = '{"targets":["hidden_teacher"]}'
        self.assertEqual(request(row), request(changed))
        self.assertEqual([m["role"] for m in request(row)["body"]["messages"]], ["system", "user"])

    def test_training_covers_role_inversions_and_contact_then_tool(self):
        rows = generate("train", 200)
        stack = [r for r in rows if r["family"] == "stack"]
        inversions = 0
        for first in stack:
            for second in stack:
                if first["targets"] == second["targets"]:
                    continue
                a, b = first["targets"][0].replace("_", " "), second["targets"][0].replace("_", " ")
                if (
                    f"on the {b}." in first["instruction"]
                    and f"on the {a}." in second["instruction"]
                ):
                    inversions += 1
        self.assertGreater(inversions, 0)
        tools = {t.replace(" ", "_") for t in POOLS["train"]["tools"]}
        self.assertTrue(
            any(r["family"] == "contact_carry" and bool(set(r["targets"]) & tools) for r in rows)
        )
        self.assertEqual(len(CHALLENGES), 6)
        self.assertEqual(sum(len(rows) for rows in CHALLENGES.values()), 24)


if __name__ == "__main__":
    unittest.main()
