import sys
import unittest
from pathlib import Path

from deployment.local_rua.evaluation.part_metrics import evaluate

sys.path.insert(0, str(Path("runs/A_part_preview_deps_20261209").resolve()))

CATEGORY = "mug:handle"


def fixture():
    return {
        "schema": "rua.paco_part_pilot.v1",
        "classes": [CATEGORY],
        "images": [
            {
                "status": "ok",
                "image_id": 1,
                "split": "val",
                "pixel_sha256": "abc",
                "source_image": {"width": 10, "height": 10},
                "parts": [
                    {
                        "category": CATEGORY,
                        "annotation": {"id": 2, "segmentation": [[2, 2, 6, 2, 6, 6, 2, 6]]},
                        "parent": {
                            "id": 3,
                            "segmentation": [[0, 0, 8, 0, 8, 8, 0, 8]],
                            "bbox": [0, 0, 8, 8],
                        },
                    },
                ],
            }
        ],
    }


def prediction(point, confidence=0.8, **extras):
    return {
        "image_id": 1,
        "category": CATEGORY,
        "point_xy": point,
        "confidence": confidence,
        **extras,
    }


def attempts(status="ok", sha="abc"):
    return [{"image_id": 1, "status": status, "pixel_sha256": sha, "latency_s": 0.1}]


class PartMetricsTests(unittest.TestCase):
    def test_duplicates_and_nonpart_points_do_not_match(self):
        detections = [prediction([3, 3]), prediction([4, 4], 0.7), prediction([0, 0], 0.6)]
        results = evaluate(fixture(), "val", detections, attempts(), 0.25)
        self.assertEqual(
            results["overall"]["dispositions"], {"hit": 1, "duplicate": 1, "false_positive": 1}
        )
        self.assertEqual(results["cases"][0]["detections"][0]["parent_annotation_id"], 3)

    def test_incomplete_annotation_does_not_turn_unmatched_point_into_false_positive(self):
        data = fixture()
        data["images"][0]["nonexhaustive"] = [CATEGORY]
        results = evaluate(data, "val", [prediction([0, 0])], attempts(), 0.25)
        self.assertEqual(results["overall"]["annotation_unknown_detections"], 1)
        self.assertEqual(results["overall"]["known_false_positives"], 0)

    def test_reported_parent_box_must_match_part_parent(self):
        detections = [prediction([3, 3], parent_bbox_xyxy=[7, 7, 9, 9])]
        result = evaluate(fixture(), "val", detections, attempts(), 0.25)
        self.assertEqual(result["overall"]["hits"], 0)

    def test_failed_attempt_retains_reference_denominator(self):
        result = evaluate(fixture(), "val", [], attempts("failed"), 0.25)
        self.assertEqual(result["overall"]["misses"], 1)
        self.assertEqual(result["overall"]["positive_image_category_attempt_failed"], 1)

    def test_attempt_ledger_rejects_missing_or_incorrect_pixels(self):
        for ledger in ([], attempts(sha="different")):
            with self.subTest(ledger=ledger), self.assertRaises(ValueError):
                evaluate(fixture(), "val", [], ledger, 0.25)

    def test_overlapping_instances_are_ambiguous(self):
        data = fixture()
        part = data["images"][0]["parts"][0]
        data["images"][0]["parts"].append(
            {
                **part,
                "annotation": {**part["annotation"], "id": 4},
                "parent": {**part["parent"], "id": 5},
            }
        )
        result = evaluate(data, "val", [prediction([3, 3])], attempts(), 0.25)
        self.assertEqual(result["overall"]["ambiguous_detections"], 1)
        self.assertEqual(result["overall"]["misses"], 2)


if __name__ == "__main__":
    unittest.main()
