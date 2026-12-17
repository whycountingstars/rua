import unittest

from semantic_acceptance import assess, wilson


class AcceptanceTests(unittest.TestCase):
    def test_perfect_small_sample_not_real_world_certificate(self):
        labels = [dict(packet_id=str(i), skill="pick") for i in range(12)]
        details = [
            dict(packet_id=str(i), variant="x", semantic_correct=True, valid=True)
            for i in range(12)
        ]
        result = assess(labels, details)["x"]
        self.assertTrue(result["exceeds_90_percent"])
        self.assertLess(result["descriptive_wilson"]["low"], 0.9)
        self.assertFalse(result["robot_deployment_approved"])

    def test_aggregate_cannot_hide_failed_rare_skill(self):
        labels = [dict(packet_id=str(i), skill="pick" if i < 19 else "spatial") for i in range(20)]
        details = [
            dict(packet_id=str(i), variant="x", semantic_correct=i < 19, valid=True)
            for i in range(20)
        ]
        result = assess(labels, details)["x"]
        self.assertTrue(result["exceeds_90_percent"])
        self.assertFalse(result["all_skills_exceed_90_percent"])

    def test_missing_stays_in_denominator(self):
        labels = [dict(packet_id="a", skill="pick"), dict(packet_id="b", skill="pick")]
        details = [dict(packet_id="a", variant="x", semantic_correct=True, valid=True)]
        result = assess(labels, details)["x"]
        self.assertEqual(result["accuracy"], 0.5)
        self.assertEqual(result["invalid_or_missing"], 1)

    def test_empty_counts_rejected(self):
        with self.assertRaises(ValueError):
            wilson(0, 0)


if __name__ == "__main__":
    unittest.main()
