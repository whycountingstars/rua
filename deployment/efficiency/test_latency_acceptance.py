import unittest

from latency_acceptance import assess_latency


class LatencyAcceptanceTest(unittest.TestCase):
    def baseline(self):
        return dict(
            latency_p50_s=10.0,
            latency_p95_s=20.0,
            visible_hits=8,
            visible_queries=18,
            fresh_valid_observations=90,
            observations=100,
            native_successes=5,
            episodes=10,
            scope="end_to_end_task",
        )

    def test_ten_times_faster_but_lower_accuracy_or_freshness_fails(self):
        base = self.baseline()
        fast = {**base, "latency_p50_s": 0.1, "latency_p95_s": 0.2, "visible_hits": 5}
        self.assertFalse(assess_latency(base, fast)["accepted"])
        fast.update(visible_hits=8, fresh_valid_observations=0)
        self.assertFalse(assess_latency(base, fast)["accepted"])

    def test_model_local_or_changed_latency_scope_not_end_to_end_proof(self):
        base = self.baseline()
        fast = {**base, "latency_p50_s": 0.5, "latency_p95_s": 1.0}
        self.assertTrue(assess_latency(base, fast)["accepted"])
        fast["scope"] = "model_local"
        self.assertFalse(assess_latency(base, fast)["accepted"])
        base["scope"] = "model_local"
        self.assertFalse(assess_latency(base, fast)["accepted"])


if __name__ == "__main__":
    unittest.main()
