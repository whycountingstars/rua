import unittest

from package11_score import score, sha_body, validate_inputs


class ScoreTests(unittest.TestCase):
    def test_alias_profiles_do_not_hide_color_errors(self):
        labels = [
            dict(
                packet_id="a",
                targets=["white_mug"],
                evaluation_group="strict",
                score_profile="strict",
            ),
            dict(
                packet_id="b",
                targets=["white_mug"],
                evaluation_group="old",
                score_profile="regression",
            ),
        ]
        rows = [
            dict(packet_id=key, condition=condition, raw='{"targets":["porcelain_mug"]}')
            for key in ["a", "b"]
            for condition in ["prior", "candidate"]
        ]
        result = score(labels, rows)
        self.assertEqual(result["strict"]["scores"]["candidate"]["correct"], 0)
        self.assertEqual(result["old"]["scores"]["candidate"]["correct"], 1)

    def test_regressions_and_missing_conditions_keep_denominator(self):
        labels = [dict(packet_id="a", targets=[]), dict(packet_id="b", targets=["tool"])]
        rows = [
            dict(packet_id="a", condition="prior", raw='{"targets":[]}'),
            dict(packet_id="b", condition="prior", raw='{"targets":["tool"]}'),
        ]
        result = score(labels, rows)["validation"]
        self.assertEqual(len(result["losses"]), 2)
        self.assertEqual(result["scores"]["candidate"]["missing"], 2)
        self.assertIsNone(result["model_wall_ratio"])

    def test_matching_response_pair_is_insufficient_without_frozen_body(self):
        plan = dict(jobs=[dict(packet_id="a", body=dict(messages=[]))])
        rows = [
            dict(packet_id="a", condition=c, body_sha256="wrong", adapter_sha256="frozen")
            for c in ["prior", "candidate"]
        ]
        with self.assertRaises(ValueError):
            validate_inputs(
                plan, rows, ["prior", "candidate"], dict(prior="frozen", candidate="frozen")
            )
        self.assertNotEqual(sha_body(dict(messages=[])), "wrong")

    def test_error_with_partial_valid_text_is_not_correct(self):
        labels = [dict(packet_id="a", targets=["tool"])]
        rows = [
            dict(packet_id="a", condition="prior", raw='{"targets":["tool"]}'),
            dict(
                packet_id="a",
                condition="candidate",
                raw='{"targets":["tool"]}',
                error="Transport interrupted",
            ),
        ]
        result = score(labels, rows)["validation"]
        self.assertEqual(result["scores"]["candidate"]["correct"], 0)
        self.assertEqual(result["losses"], ["a"])


if __name__ == "__main__":
    unittest.main()
