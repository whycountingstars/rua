import unittest

from review_semantic_run import decode
from semantic_score import check_prediction, score


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.labels = [
            dict(packet_id="a", route="plan_sequence", targets=["alphabet_soup", "tomato_sauce"]),
            dict(packet_id="b", route="direct_vla", targets=[]),
        ]

    def test_shorter_answer_cannot_discard_second_target(self):
        result = score(
            self.labels,
            [
                dict(
                    packet_id="a",
                    variant="compact",
                    model_total_s=0.1,
                    prediction=dict(route="plan_sequence", targets=["alphabet_soup"]),
                )
            ],
        )
        row = result["variants"]["compact"]
        self.assertEqual(row["semantic_correct"], 0)
        self.assertEqual(row["total"], 2)
        self.assertEqual(row["missing_predictions"], 1)
        self.assertEqual(row["missing_input_tokens"], 2)
        self.assertFalse(result["latency_ratio_reported"])

    def test_target_order_is_not_sequence_order(self):
        row = dict(
            packet_id="a",
            variant="full",
            model_total_s=1,
            prediction=dict(route="plan_sequence", targets=["tomato_sauce", "alphabet_soup"]),
        )
        self.assertTrue(score(self.labels[:1], [row])["details"][0]["semantic_correct"])

    def test_invalid_oracle_and_duplicates_rejected(self):
        for value in [
            dict(route="finish", targets=[]),
            dict(route="direct_vla", targets=[], native_success=True),
            dict(route="direct_vla", targets=["butter", "butter"]),
        ]:
            with self.assertRaises(ValueError):
                check_prediction(value)

    def test_missing_timing_is_not_zero(self):
        value = dict(packet_id="b", variant="full", prediction=dict(route="direct_vla", targets=[]))
        result = score(self.labels[1:], [value])["variants"]["full"]
        self.assertIsNone(result["measured_model_total_s"])
        self.assertEqual(result["missing_latency"], 1)

    def test_no_predictions_cannot_be_a_model_benchmark(self):
        with self.assertRaises(ValueError):
            score(self.labels, [])

    def test_instruction_book_does_not_require_hidden_black_book_taxonomy(self):
        labels = [dict(packet_id="a", route="unsupported_target_fallback", targets=["black_book"])]
        rows = [
            dict(
                packet_id="a",
                variant="full",
                prediction=dict(route="unsupported_target_fallback", targets=["book"]),
            )
        ]
        result = score(labels, rows)["variants"]["full"]
        self.assertEqual(result["semantic_correct"], 1)
        self.assertEqual(result["strict_semantic_correct"], 0)

    def test_compact_cannot_silently_repair_missing_or_extra_fields(self):
        for raw in ("plan_sequence", "direct_vla,[]", "plan_sequence|butter|basket"):
            with self.assertRaises(ValueError):
                decode(raw, "compact")

    def test_full_and_compact_keep_all_targets(self):
        full = decode('{"route":"plan_sequence","targets":["butter","milk"]}', "full")
        compact = decode("plan_sequence|butter,milk", "compact")
        self.assertEqual(full, compact)

    def test_unknown_color_name_alias_is_not_internal_taxonomy_requirement(self):
        labels = [
            dict(packet_id="a", route="unsupported_target_fallback", targets=["white_yellow_mug"])
        ]
        rows = [
            dict(
                packet_id="a",
                variant="new",
                prediction=dict(
                    route="unsupported_target_fallback", targets=["yellow_and_white_mug"]
                ),
            )
        ]
        self.assertTrue(score(labels, rows)["details"][0]["semantic_correct"])

    def test_two_aliases_cannot_count_as_one_target(self):
        labels = [dict(packet_id="a", route="unsupported_target_fallback", targets=["black_book"])]
        rows = [
            dict(
                packet_id="a",
                variant="new",
                prediction=dict(
                    route="unsupported_target_fallback", targets=["book", "black_book"]
                ),
            )
        ]
        self.assertFalse(score(labels, rows)["details"][0]["semantic_correct"])


if __name__ == "__main__":
    unittest.main()
