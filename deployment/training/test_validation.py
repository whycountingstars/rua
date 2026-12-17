import unittest

from validation import summarize_validation


class ValidationTest(unittest.TestCase):
    def test_includes_late_visible_examples_not_first_four_only(self):
        records = [
            dict(sample_id=str(i), answer=dict(visibility=c))
            for i, c in enumerate(["unknown", "unknown", "unknown", "absent", "visible", "visible"])
        ]
        called = []

        def evaluate(row):
            called.append(row["sample_id"])
            return 12 if row["answer"]["visibility"] == "visible" else 0

        result = summarize_validation(records, evaluate)
        self.assertEqual(len(called), 6)
        self.assertEqual(result["per_class"]["visible"], 12)
        self.assertEqual(result["mean_example_loss"], 4)
        self.assertEqual(result["class_counts"]["visible"], 2)

    def test_missing_class_or_nonfinite_loss_is_rejected(self):
        with self.assertRaises(ValueError):
            summarize_validation([dict(answer=dict(visibility="unknown"))], lambda r: 0)
        rows = [
            dict(sample_id=c, answer=dict(visibility=c)) for c in ("visible", "unknown", "absent")
        ]
        with self.assertRaises(ValueError):
            summarize_validation(rows, lambda r: float("nan"))


if __name__ == "__main__":
    unittest.main()
