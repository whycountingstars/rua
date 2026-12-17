import unittest

from coverage_gate import coverage_report


class CoverageGateTest(unittest.TestCase):
    def row(self, target, visibility):
        return dict(target_id=target, answer=dict(visibility=visibility))

    def test_negative_only_exposure_does_not_prove_positive_target_coverage(self):
        splits = dict(
            train=[self.row("can", "visible"), self.row("mug", "absent")],
            validation=[self.row("can", "visible")],
            test=[self.row("mug", "visible")],
        )
        result = coverage_report(splits)
        self.assertFalse(result["known_target_generalization_ready"])
        self.assertEqual(
            result["evaluation"]["test"]["missing_positive_training_targets"], {"mug": 1}
        )


if __name__ == "__main__":
    unittest.main()
