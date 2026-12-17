import tempfile
import unittest
from pathlib import Path

from accounting import normalize_usage, paired_acceptance, summarize_attempts
from transport import MeteredTransport


class AccountingTest(unittest.TestCase):
    def attempt(self, key, total, model="planner"):
        return dict(
            attempt_id=key,
            model=model,
            usage=dict(
                prompt_tokens=total - 10,
                completion_tokens=10,
                prompt_tokens_details=dict(cached_tokens=20),
            ),
        )

    def episode(self, seed, success, total):
        return dict(
            suite="libero",
            task=0,
            seed=seed,
            max_episode_steps=600,
            environment_success=success,
            internal_retry_audit_complete=True,
            initial_images={"agentview": "fixed_rgb"},
            max_turns=6,
            accounting=summarize_attempts([self.attempt("a", total)]),
        )

    def test_cached_tokens_still_count_and_reasoning_not_double_counted(self):
        value = normalize_usage(
            dict(
                input_tokens=100,
                output_tokens=30,
                cached_input_tokens=80,
                reasoning_output_tokens=20,
            )
        )
        self.assertEqual(value["total_tokens"], 130)
        self.assertEqual(value["uncached_input_tokens"], 20)

    def test_gateway_total_includes_additional_reasoning(self):
        value = normalize_usage(
            dict(
                prompt_tokens=2408,
                completion_tokens=34,
                total_tokens=2451,
                completion_tokens_details=dict(reasoning_tokens=9),
            )
        )
        self.assertEqual(value["total_tokens"], 2451)
        self.assertEqual(value["provider_extra_tokens"], 9)

    def test_workers_retries_unknown_usage_and_duplicate_aggregate(self):
        attempts = [self.attempt("a", 100), self.attempt("b", 60, "4b")]
        self.assertEqual(summarize_attempts(attempts)["total_tokens"], 160)
        attempts.append(dict(attempt_id="failed", model="planner", usage=None))
        self.assertIsNone(summarize_attempts(attempts)["total_tokens"])
        with self.assertRaises(ValueError):
            summarize_attempts(attempts + [attempts[0]])

    def test_low_tokens_without_success_improvement_fails(self):
        self.assertFalse(
            paired_acceptance([self.episode(0, False, 1000)], [self.episode(0, False, 50)])[
                "accepted"
            ]
        )
        self.assertTrue(
            paired_acceptance([self.episode(0, False, 1000)], [self.episode(0, True, 100)])[
                "accepted"
            ]
        )

    def test_missing_pairs_and_success_regression_fail(self):
        self.assertFalse(
            paired_acceptance([self.episode(0, True, 1000)], [self.episode(1, True, 50)])["paired"]
        )
        left = [
            self.episode(0, True, 1000),
            self.episode(1, False, 1000),
            self.episode(2, False, 1000),
        ]
        right = [self.episode(0, False, 50), self.episode(1, True, 50), self.episode(2, True, 50)]
        self.assertFalse(paired_acceptance(left, right)["accepted"])

    def test_invalid_usage_never_becomes_zero(self):
        for usage in (
            None,
            {},
            dict(input_tokens=True, output_tokens=3),
            dict(input_tokens=2, output_tokens=3, cached_input_tokens=4),
        ):
            self.assertIsNone(normalize_usage(usage))

    def test_opaque_retries_or_changed_frame_cannot_pass_final_acceptance(self):
        baseline = self.episode(0, False, 1000)
        candidate = self.episode(0, True, 50)
        baseline["internal_retry_audit_complete"] = False
        self.assertFalse(paired_acceptance([baseline], [candidate])["accepted"])
        baseline["internal_retry_audit_complete"] = True
        candidate["initial_images"] = {"agentview": "different_rgb"}
        self.assertFalse(paired_acceptance([baseline], [candidate])["accepted"])

    def test_transport_keeps_failed_attempt_and_refuses_unknown_usage_retry(self):
        calls = []

        def failed(*args):
            calls.append(args)
            return 503, {"error": "busy"}

        with tempfile.TemporaryDirectory() as folder:
            meter = MeteredTransport(failed, Path(folder) / "ledger.jsonl", "planner")
            self.assertEqual(meter("url", {"messages": []}, 1)[0], 503)
            self.assertEqual(meter("url", {"messages": []}, 1)[0], 400)
            self.assertEqual(len(calls), 1)
            self.assertFalse(meter.summary()["usage_complete"])

    def test_token_ceiling_is_enforced_between_requests(self):
        with tempfile.TemporaryDirectory() as folder:

            def post(*args):
                return 200, {"usage": self.attempt("a", 100)["usage"]}

            meter = MeteredTransport(
                post, Path(folder) / "ledger.jsonl", "planner", known_token_budget=100
            )
            self.assertEqual(meter("url", {"messages": []}, 1)[0], 200)
            self.assertEqual(meter("url", {"messages": []}, 1)[0], 400)
            self.assertEqual(meter.summary()["total_tokens"], 100)


if __name__ == "__main__":
    unittest.main()
