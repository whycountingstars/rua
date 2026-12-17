import unittest

from b4_geometry import class_nms, fixed_crops, map_detection
from b4_reliability_audit import failures_in_order


class FailureRuns(unittest.TestCase):
    def test_invisible_and_hits_break_continuity_and_sort_time(self):
        def row(t, pixels=10, hit=False):
            return dict(
                simulation_time_s=t, visible_pixels=pixels, hit=hit,
                camera="camera", target="target", frame_id=str(t),
            )

        runs = failures_in_order([
            row(4), row(1), row(2), row(3, pixels=0), row(5, hit=True), row(6)
        ])
        self.assertEqual([r["observations"] for r in runs], [2, 1, 1])
        self.assertEqual([r["observed_span_s"] for r in runs], [1, 0, 0])


class CropGeometry(unittest.TestCase):
    def test_grid_original_coordinate_mapping_and_boundary_policy(self):
        crops = fixed_crops(640, 640)
        self.assertEqual(crops, [(0, 0, 384, 384), (256, 0, 640, 384),
                                 (0, 256, 384, 640), (256, 256, 640, 640)])
        detection = dict(category="bowl", confidence=0.9,
                         bbox_xyxy=[10, 20, 30, 40], anchor_xy=[20, 30])
        mapped = map_detection(detection, crops[-1], 640, 640)
        self.assertEqual(mapped["anchor_xy"], [276, 286])
        self.assertEqual(mapped["bbox_xyxy"], [266, 276, 286, 296])
        edge = dict(detection, bbox_xyxy=[0, 20, 30, 40])
        self.assertIsNone(map_detection(edge, crops[-1], 640, 640))
        self.assertIsNotNone(map_detection(edge, crops[0], 640, 640))

    def test_nms_preserves_classes_separated_instances_and_deterministic_order(self):
        one = dict(category="bowl", confidence=0.8,
                   bbox_xyxy=[10, 10, 30, 30], anchor_xy=[20, 20])
        duplicate = dict(one, confidence=0.9)
        other = dict(one, bbox_xyxy=[40, 10, 60, 30], anchor_xy=[50, 20])
        different = dict(one, category="cup")
        self.assertEqual(class_nms([one, duplicate, other, different]),
                         [duplicate, other, different])


if __name__ == "__main__":
    unittest.main()
