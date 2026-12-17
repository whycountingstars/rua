import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from deployment.local_rua.evaluation.model_wait_ledger import ModelWaitLedger, load_calls


class ModelWaitLedgerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "model_calls.jsonl"
        self.ledger = ModelWaitLedger(self.path, episode_id="ep1")

    def call(self, component, submitted, finished, **kwargs):
        return self.ledger.record_call(
            component, submitted_s=submitted, finished_s=finished, **kwargs
        )

    def test_wait_union_keeps_operations_outside_explicit_intervals(self):
        self.call("planner", 1, 5, blocking_intervals_s=[(1, 3), (4, 5)])
        self.call("vision", 2, 6, blocking_intervals_s=[(2, 3.5)], usage_applicable=False)
        self.call("vla", 6, 8, blocking_intervals_s=[], usage_applicable=False)
        result = self.ledger.summary()
        self.assertEqual(result["model_wait_s"], 3.5)
        self.assertEqual(result["client_call_union_s"], 7)
        self.assertEqual(result["client_call_sum_s"], 10)

    def test_unknown_failed_usage_and_wait_are_not_zero(self):
        self.call("planner", 1, 2, status="timeout")
        self.call("vision", 2, 3, blocking_intervals_s=[(2, 3)], usage_applicable=False)
        result = self.ledger.summary()
        self.assertIsNone(result["model_wait_s"])
        self.assertEqual(result["known_model_wait_s"], 1)
        self.assertIsNone(result["tokens"]["total_tokens"])
        self.assertEqual(result["status_counts"]["timeout"], 1)
        self.assertEqual(result["unknown_token_calls"]["total_tokens"], 1)

    def test_provider_total_preserves_cached_and_unitemized_usage(self):
        self.call(
            "planner",
            1,
            2,
            blocking_intervals_s=[(1, 2)],
            usage={
                "input_tokens": 100,
                "output_tokens": 20,
                "cached_input_tokens": 80,
                "reasoning_tokens": 10,
                "total_tokens": 125,
            },
        )
        self.call(
            "semantic",
            2,
            3,
            blocking_intervals_s=[(2, 3)],
            usage={"input_tokens": 10, "output_tokens": 2},
        )
        result = self.ledger.summary()
        self.assertEqual(result["tokens"]["total_tokens"], 137)
        self.assertEqual(result["known_token_sums"]["cached_input_tokens"], 80)
        self.assertIsNone(result["tokens"]["cached_input_tokens"])

    def test_concurrent_append_keeps_request_records_intact(self):
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(
                executor.map(
                    lambda n: self.call(
                        "vision", n, n + 1, blocking_intervals_s=[], usage_applicable=False
                    ),
                    range(80),
                )
            )
        self.assertEqual(len(load_calls(self.path)), 80)
        self.assertEqual(self.ledger.summary()["model_wait_s"], 0)

    def test_rejects_bad_intervals(self):
        with self.assertRaises(ValueError):
            self.call("planner", 1, 2, blocking_intervals_s=[(1, 3)])
        self.assertEqual(load_calls(self.path), [])

    def test_duplicate_request_rejected_before_it_corrupts_ledger(self):
        self.call("planner", 1, 2, request_id="request1")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.call("planner", 3, 4, request_id="request1")
        self.assertEqual(len(load_calls(self.path)), 1)

    def test_failure_retry_usage_is_counted_even_if_no_action_is_consumed(self):
        self.call(
            "planner",
            1,
            2,
            status="invalid_format",
            blocking_intervals_s=[(1, 2)],
            usage={"input_tokens": 30, "output_tokens": 4},
        )
        self.call(
            "planner",
            2,
            4,
            blocking_intervals_s=[(2, 4)],
            usage={"input_tokens": 40, "output_tokens": 6},
            consumed_s=5,
        )
        result = self.ledger.summary()
        self.assertEqual(result["tokens"]["total_tokens"], 80)
        self.assertEqual(result["model_wait_s"], 3)

    def test_parallel_component_waits_are_not_summed_twice(self):
        self.call("vision", 1, 6, blocking_intervals_s=[(4, 6)], usage_applicable=False)
        self.call("semantic", 2, 7, blocking_intervals_s=[(4, 7)])
        result = self.ledger.summary()
        self.assertEqual(result["model_wait_s"], 3)
        self.assertEqual(result["components"]["vision"]["model_wait_s"], 2)
        self.assertEqual(result["components"]["semantic"]["model_wait_s"], 3)

    def test_invalid_metadata_does_not_append(self):
        cases = [
            {"usage_applicable": "false"},
            {"request_id": ""},
            {"request_id": 4},
            {"usage": {"input_tokens": True}},
            {"usage": []},
            {"started_s": 0},
            {"consumed_s": 1},
            {"server_inference_s": float("nan")},
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.call("planner", 1, 2, **kwargs)
        self.assertEqual(load_calls(self.path), [])

    def test_reopening_same_episode_preserves_existing_usage(self):
        self.call("planner", 1, 2, usage={"input_tokens": 10, "output_tokens": 2})
        reopened = ModelWaitLedger(self.path, episode_id="ep1")
        self.assertEqual(reopened.summary()["tokens"]["total_tokens"], 12)

    def test_call_duration_is_not_substituted_for_unknown_server_time(self):
        self.call("vla", 1, 8, blocking_intervals_s=[], usage_applicable=False)
        result = self.ledger.summary()
        self.assertEqual(result["client_call_sum_s"], 7)
        self.assertEqual(result["model_wait_s"], 0)
        self.assertEqual(result["unknown_server_inference_calls"], 1)

    def test_explicit_zero_token_usage_is_distinct_from_unknown(self):
        self.call("semantic", 1, 2, usage={"input_tokens": 0, "output_tokens": 0})
        result = self.ledger.summary()
        self.assertEqual(result["tokens"]["total_tokens"], 0)
        self.assertEqual(result["unknown_token_calls"]["total_tokens"], 0)


if __name__ == "__main__":
    unittest.main()
