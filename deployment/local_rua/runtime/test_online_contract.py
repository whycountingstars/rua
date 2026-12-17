import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from online_pipeline import OnlineEpisode
from planner_client import normalized_usage, validate_plan
from visual_goal_verifier import check_goal, resolve_class


def goal(target="red mug", relation="on_top_of", reference="plate"):
    return dict(
        target=target,
        target_kind="object",
        part="",
        detector_class="red_mug",
        appearance="red ceramic mug",
        relation=relation,
        reference=reference,
        reference_appearance="white plate",
        completion_cue="target released",
        assertion="The red ceramic mug is released on top of the white plate.",
    )


def stage_row():
    return dict(
        id="s1",
        subject="red mug",
        destination="plate",
        skill="pick_place",
        instruction="put the red mug on the plate",
        acceptance="The red mug is resting on the plate and released",
        acceptance_goal=goal(),
        requires=[],
    )


class OnlineContractTests(unittest.TestCase):
    def test_on_relation_is_preserved_in_policy_instruction(self):
        row = stage_row()
        self.assertEqual(validate_plan({"stages": [row]}), [row])
        self.assertEqual(OnlineEpisode.skill_instruction(row), row["instruction"])

    def test_acceptance_goal_rejects_unsupported_relation_and_wrong_target(self):
        row = stage_row()
        row["acceptance_goal"]["relation"] = "near"
        with self.assertRaises(ValueError):
            validate_plan({"stages": [row]})

    def test_wallet_on_box_is_a_valid_visual_goal(self):
        row = stage_row()
        row["subject"] = "blue wallet"
        row["destination"] = "cardboard box"
        row["instruction"] = "put the blue wallet on the cardboard box"
        row["acceptance_goal"] = dict(
            target="blue wallet",
            target_kind="object",
            part="",
            detector_class="wallet",
            appearance="blue leather wallet",
            relation="on_top_of",
            reference="cardboard box",
            reference_appearance="open brown cardboard box",
            completion_cue="target released",
            assertion="The blue wallet is released on top of the open brown cardboard box.",
        )
        self.assertEqual(validate_plan({"stages": [row]}), [row])
        row = stage_row()
        row["acceptance_goal"]["target"] = "blue wallet"
        with self.assertRaises(ValueError):
            validate_plan({"stages": [row]})

    def test_one_word_vision_verdict_is_accepted_without_json(self):
        from planner_client import parse_json

        self.assertEqual(parse_json("PASS"), {"status": "pass"})
        self.assertEqual(parse_json("UNKNOWN"), {"status": "unknown"})

    def test_verifier_uses_local_visual_model_and_keeps_evidence(self):
        episode = object.__new__(OnlineEpisode)
        episode.available = lambda: True
        episode.sim = SimpleNamespace()
        row = stage_row()
        captured = {}

        def verify(simulation, stage):
            captured["goal"] = stage["acceptance_goal"]
            return {"status": "pass", "evidence_source": "local_visual_detector"}

        episode.verifier = SimpleNamespace(verify=verify)
        episode.emit = lambda *a, **k: None
        result = episode.verify(row)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(captured["goal"], row["acceptance_goal"])
        self.assertEqual(result["evidence_source"], "local_visual_detector")

    def test_vision_model_vocabulary_and_inside_geometry_fail_closed(self):
        names = {"alphabet_soup", "basket", "cream_cheese"}
        self.assertEqual(resolve_class("alphabet soup can", names), "alphabet_soup")
        self.assertIsNone(resolve_class("blue wallet", names))
        goal_value = dict(
            target="alphabet soup can",
            target_kind="object",
            part="",
            detector_class="alphabet_soup",
            appearance="alphabet soup",
            relation="inside",
            reference="basket",
            reference_appearance="basket",
            completion_cue="released",
            assertion="The alphabet soup can is inside the basket.",
        )
        target = dict(
            category="alphabet_soup",
            confidence=0.98,
            bbox_xyxy=[30, 30, 60, 60],
            anchor_xy=[45, 45],
        )
        basket = dict(
            category="basket", confidence=0.98, bbox_xyxy=[0, 0, 100, 100], anchor_xy=[50, 50]
        )
        findings = [{"name": "agentview", "capture": None, "detections": [target, basket]}]
        passed = check_goal(goal_value, findings, names, gripper_open=True)
        self.assertEqual(passed["status"], "pass")
        target["bbox_xyxy"] = [130, 30, 160, 60]
        failed = check_goal(goal_value, findings, names, gripper_open=True)
        self.assertEqual(failed["status"], "fail")
        unknown = check_goal(
            {**goal_value, "target": "blue wallet", "detector_class": "wallet"},
            findings,
            names,
            gripper_open=True,
        )
        self.assertEqual(unknown["status"], "unknown")
        part_goal = {**goal_value, "target_kind": "part", "part": "upper edge of screen"}
        part_goal["target"] = "alphabet soup can"
        self.assertEqual(
            check_goal(part_goal, findings, names, gripper_open=True)["reason"],
            "part_detector_not_available",
        )
        unstable = check_goal(
            {**goal_value, "completion_cue": "released and settled"},
            findings,
            names,
            gripper_open=True,
        )
        self.assertEqual(unstable["reason"], "temporal_stability_not_measured")
        stacked = check_goal(
            {**goal_value, "relation": "on_top_of"}, findings, names, gripper_open=True
        )
        self.assertEqual(stacked["status"], "unknown")

    def test_late_vla_chunk_is_counted_but_not_executed(self):
        calls = []
        episode = object.__new__(OnlineEpisode)
        episode.sim = SimpleNamespace(
            steps=0, success=False, vla_observation=lambda: {"task_descriptions": "task"}
        )
        episode.vla_calls = 0
        permitted = [True]
        episode.available = lambda: permitted[0]
        episode.emit = lambda *a, **k: None
        episode.step = lambda *a: self.fail("Late actions must not execute")

        def predict(*args, **kwargs):
            permitted[0] = False
            return np.zeros((5, 7))

        episode.vla = SimpleNamespace(predict=predict)
        episode.ledger = SimpleNamespace(record_call=lambda *a, **k: calls.append(k))
        episode.chunks("pick", 5)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["status"], "ok")
        self.assertFalse(calls[0]["usage_applicable"])

    def test_invalid_chunk_cannot_execute_and_retains_failed_request(self):
        episode = object.__new__(OnlineEpisode)
        episode.sim = SimpleNamespace(steps=0, success=False, vla_observation=lambda: {})
        episode.available = lambda: True
        episode.vla_calls = 0
        episode.vla = SimpleNamespace(predict=lambda *a, **k: np.full((5, 7), np.nan))
        calls = []
        episode.ledger = SimpleNamespace(record_call=lambda *a, **k: calls.append(k))
        episode.step = lambda *a: self.fail("Invalid actions must not execute")
        with self.assertRaises(ValueError):
            episode.chunks("pick", 5)
        self.assertEqual(calls[0]["status"], "failed")

    def test_plan_rejects_future_dependencies_and_simulator_truth_fields(self):
        row = stage_row()
        row["requires"] = ["s2"]
        with self.assertRaises(ValueError):
            validate_plan({"stages": [row]})
        row["requires"] = []
        row["body_xpos"] = [0, 0, 0]
        with self.assertRaises(ValueError):
            validate_plan({"stages": [row]})

    def test_missing_usage_is_not_zero_and_provider_total_is_retained(self):
        self.assertIsNone(normalized_usage(None))
        usage = normalized_usage({"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 16})
        self.assertEqual(usage["total_tokens"], 16)
        self.assertIsNone(usage["cached_input_tokens"])

    def test_unknown_does_not_commit_a_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            episode = object.__new__(OnlineEpisode)
            episode.out = Path(directory)
            row = stage_row()
            episode.planner = SimpleNamespace(ask=lambda *a, **k: {"stages": [row]})
            episode.sim = SimpleNamespace(task_language="put soup in basket", success=False)
            episode.args = SimpleNamespace(stage_rounds=2, check_every=10)
            episode.available = lambda: True
            episode.emit = lambda *a, **k: None
            episode.approach = lambda *a: None
            episode.chunks = lambda *a: None
            episode.verify = lambda *a: {"status": "unknown"}
            episode.completed = []
            self.assertEqual(episode.staged(), "stage_unresolved")
            self.assertEqual(episode.completed, [])
            self.assertEqual(json.loads((episode.out / "plan.json").read_text())["stages"], [row])


if __name__ == "__main__":
    unittest.main()
