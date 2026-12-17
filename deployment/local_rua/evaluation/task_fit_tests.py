import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from task_fit_catalog import expressions, flatten_goals

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"
sys.path.insert(0, str(ROOT / "deployment/local_rua/runtime"))
from task_fit_episode import SeededVLA  # noqa: E402


class FitContracts(unittest.TestCase):
    def test_goal_count_does_not_count_unchanged_initial_conditions_as_actions(self):
        tree = expressions(
            "(define (:init (On a table) (On b table)) (:goal (And (On a table) (In b box))))"
        )
        tags = {node[0]: node for node in tree if isinstance(node, list)}
        goals = flatten_goals(tags[":goal"])
        init = flatten_goals(tags[":init"])
        self.assertEqual(len(goals), 2)
        self.assertEqual(sum(g not in init for g in goals), 1)

    def test_trailing_bddl_tokens_are_not_silently_discarded(self):
        with self.assertRaises(ValueError):
            expressions("(define (:goal (On a b))) )")

    def test_conjunction_not_mistaken_for_one_goal(self):
        self.assertEqual(
            flatten_goals([":goal", ["And", ["On", "a", "b"], ["Close", "drawer"]]]),
            [["On", "a", "b"], ["Close", "drawer"]],
        )

    def test_noise_seed_sequence_restarts_for_each_episode(self):
        records = []
        client = SimpleNamespace(predict=lambda obs, options: records.append(dict(options)))
        first = SeededVLA(client)
        first.predict({}, options={"mode": "eval"})
        first.predict({}, options={"mode": "eval"})
        SeededVLA(client).predict({}, options={"mode": "eval"})
        self.assertEqual([r["noise_seed"] for r in records], [26120900, 26120901, 26120900])
        self.assertTrue(all(r["mode"] == "eval" for r in records))

    def test_scene_results_are_not_policy_episodes(self):
        plan = json.loads((OUT / "scene_plan_v2.json").read_bytes())
        self.assertEqual(len(plan["cases"]), 12)
        for _, _, name in plan["cases"]:
            result = json.loads((OUT / "scenes_v2" / name / "result.json").read_bytes())
            self.assertFalse(result["policy_episode"])
            self.assertTrue(result["scene_probe_only"])

    def test_degenerate_scenes_are_detected_by_actual_native_predicate(self):
        for name in ["truncated_study_1", "truncated_study_2"]:
            result = json.loads((OUT / "scenes_v2" / name / "result.json").read_bytes())
            self.assertTrue(result["initial_native_success"])
            self.assertTrue(all(result["initial_goal_values_evaluation_only"]))

    def test_simulator_labels_do_not_enter_vision_records(self):
        for file in (OUT / "scenes_v2").glob("*/current_vision/observations.jsonl"):
            for line in file.read_bytes().splitlines():
                row = json.loads(line)
                self.assertNotIn("ground_truth", row)
                self.assertNotIn("obj_body_id", row)
                self.assertNotIn("goal_predicates", row)


if __name__ == "__main__":
    unittest.main()
