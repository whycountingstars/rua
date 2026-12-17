import unittest

from deployment.training.select_part_candidates import select


class CandidateSelectionTests(unittest.TestCase):
    def test_selects_one_point_per_predicted_object_using_both_confidences(self):
        common = {"image_id": 1, "category": "mug:handle", "parent_bbox_xyxy": [0, 0, 20, 20]}
        first = {**common, "confidence": 0.9, "parent_confidence": 0.4}
        second = {**common, "confidence": 0.8, "parent_confidence": 0.9}
        other = {**second, "parent_bbox_xyxy": [30, 30, 50, 50]}
        self.assertEqual(select([first, second, other]), [second, other])

    def test_does_not_merge_images_or_categories_and_rejects_missing_parent(self):
        a = {"image_id": 1, "category": "mug:handle", "confidence": 0.8}
        b = {**a, "parent_bbox_xyxy": [0, 0, 10, 10]}
        c = {**b, "image_id": 2}
        d = {**b, "category": "bottle:cap"}
        self.assertEqual(select([a, b, c, d, {**b, "confidence": 0.09}]), [b, c, d])


if __name__ == "__main__":
    unittest.main()
