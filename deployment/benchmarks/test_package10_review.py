import copy
import hashlib
import json
import unittest

from package10_review import audit


class ReviewTests(unittest.TestCase):
    def fixture(self):
        body = dict(messages=[dict(role="user", content="Move the cube")], max_tokens=96)
        plan = dict(jobs=[dict(packet_id="a", body=body)])
        encoded = json.dumps(body, sort_keys=True, ensure_ascii=False).encode()
        sha = hashlib.sha256(encoded).hexdigest()
        predictions = [
            dict(
                packet_id="a",
                condition=condition,
                body_sha256=sha,
                adapter_enabled=condition == "adapter",
                adapter_sha256="frozen",
                generated_ids=[4754, 248046],
                streamed_ids=[4754, 248046],
                usage=dict(prompt_tokens=12, completion_tokens=2, total_tokens=14),
            )
            for condition in ["baseline", "adapter"]
        ]
        return plan, predictions

    def test_agreeing_pairs_still_must_match_plan(self):
        plan, predictions = self.fixture()
        self.assertEqual(audit(plan, predictions, "frozen")["total_tokens"], 28)
        for row in predictions:
            row["body_sha256"] = "same_wrong_body"
        with self.assertRaises(ValueError):
            audit(plan, predictions, "frozen")

    def test_candidate_toggle_usage_and_coverage_are_required(self):
        plan, predictions = self.fixture()
        for field, value in [
            ("adapter_enabled", False),
            ("adapter_sha256", "other_checkpoint"),
            ("streamed_ids", [248046]),
            ("usage", dict(prompt_tokens=12, completion_tokens=2, total_tokens=1)),
        ]:
            with self.subTest(field=field):
                altered = copy.deepcopy(predictions)
                altered[1][field] = value
                with self.assertRaises(ValueError):
                    audit(plan, altered, "frozen")
        with self.assertRaises(ValueError):
            audit(plan, predictions[:1], "frozen")


if __name__ == "__main__":
    unittest.main()
