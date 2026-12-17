import unittest

from package10_score import BENCH_ALIASES, evaluate, extract


class Package10ScoreTests(unittest.TestCase):
    def test_color_loss_is_error_not_alias(self):
        labels = [dict(packet_id="a", targets=["yellow_and_white_mug"])]
        rows = [dict(packet_id="a", condition="adapter", raw='{"targets":["yellow_mug"]}')]
        self.assertEqual(evaluate(labels, rows)["summary"]["adapter"]["correct"], 0)

    def test_two_objects_and_misses_stay_in_denominator(self):
        labels = [dict(packet_id="a", targets=["frame", "tool"]), dict(packet_id="b", targets=[])]
        rows = [dict(packet_id="a", condition="x", raw='{"targets":["frame"]}')]
        result = evaluate(labels, rows)["summary"]["x"]
        self.assertEqual(result["correct"], 0)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["missing"], 1)
        self.assertIsNone(result["total_tokens"])

    def test_format_and_alias_duplicate_rejected(self):
        for raw in ['{"targets":["red cube"]}', '{"targets":["book","black_book"]}']:
            with self.assertRaises(ValueError):
                extract(raw, BENCH_ALIASES)

    def test_synthetic_names_not_merged_with_benchmark_taxonomy(self):
        self.assertEqual(extract('{"targets":["black_bowl"]}'), ["black_bowl"])
        self.assertEqual(extract('{"targets":["akita_black_bowl"]}', BENCH_ALIASES), ["black_bowl"])

    def test_entire_missing_condition_is_not_dropped(self):
        labels = [dict(packet_id="a", targets=["cube"])]
        rows = [dict(packet_id="a", condition="baseline", raw='{"targets":["cube"]}')]
        result = evaluate(labels, rows, expected_conditions=["baseline", "adapter"])
        self.assertEqual(result["summary"]["adapter"]["total"], 1)
        self.assertEqual(result["summary"]["adapter"]["missing"], 1)
        self.assertEqual(result["summary"]["adapter"]["accuracy"], 0)


if __name__ == "__main__":
    unittest.main()
