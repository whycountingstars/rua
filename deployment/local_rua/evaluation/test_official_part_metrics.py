import unittest

from .official_part_metrics import score
from .test_part_metrics import CATEGORY, attempts, fixture, prediction


class OfficialPartMetricsTests(unittest.TestCase):
    def test_missing_and_wrong_parent_boxes_are_separate_from_correct_point(self):
        for extras in ({}, {"parent_bbox_xyxy": [8, 8, 9, 9]}):
            with self.subTest(extras=extras):
                pred = prediction([3, 3], 0.1, pixel_sha256="abc", **extras)
                report = score(fixture(), [pred], attempts())
                self.assertEqual(report["point"]["overall"]["hits"], 1)
                self.assertEqual(report["with_predicted_parent"]["overall"]["hits"], 0)
                self.assertEqual(report["with_predicted_parent"]["overall"]["annotated_parts"], 1)
                self.assertEqual(
                    report["accepted_detections_without_predicted_parent"], int(not extras)
                )

    def test_parent_hits_include_correct_parent_boxes(self):
        pred = prediction([3, 3], pixel_sha256="abc", parent_bbox_xyxy=[0, 0, 8, 8])
        report = score(fixture(), [pred], attempts())
        self.assertEqual(report["with_predicted_parent"]["overall"]["hits"], 1)
        with self.assertRaises(ValueError):
            score(fixture(), [dict(pred, parent_association=False)], attempts())

    def test_failed_negative_is_not_a_correct_rejection_and_duplicates_are_one_alarm(self):
        data = fixture()
        template = dict(data["images"][0], parts=[], explicit_negative=[CATEGORY])
        data["images"] = [dict(template, image_id=i) for i in range(1, 4)]
        ledger = [
            dict(attempts()[0], image_id=i, status="failed" if i == 2 else "ok")
            for i in range(1, 4)
        ]
        pred = prediction([3, 3], pixel_sha256="abc")
        report = score(data, [pred, pred, dict(pred, confidence=0.099, image_id=3)], ledger)
        negative = report["negatives_by_category"][CATEGORY]
        self.assertEqual(negative["false_alarm_queries"], 1)
        self.assertEqual(negative["failed_queries"], 1)
        self.assertEqual(negative["correct_rejections"], 1)
        self.assertEqual(negative["false_alarm_rate_on_completed"], 0.5)
        self.assertEqual(negative["correct_rejections_per_all"], 1 / 3)

    def test_missing_pixel_digest_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "pixel digest"):
            score(fixture(), [prediction([3, 3])], attempts())
