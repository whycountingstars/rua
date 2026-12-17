import unittest

from segmentation_locator import SegmentationLocator, TargetQuery, resolve_detection


class LocatorBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.detections = [
            dict(category="bowl", confidence=0.9, bbox_xyxy=[20, 10, 40, 30], anchor_xy=[30, 20]),
            dict(category="bowl", confidence=0.8, bbox_xyxy=[1, 10, 10, 30], anchor_xy=[5, 20]),
        ]

    def test_instance_suffix_cannot_resolve_ambiguity(self):
        self.assertIsNone(resolve_detection(self.detections, TargetQuery("bowl_2", "bowl"), 0.5))
        self.assertEqual(
            resolve_detection(self.detections, TargetQuery("bowl_1", "bowl", 0), 0.5)["anchor_xy"],
            [5, 20],
        )
        self.assertIsNone(resolve_detection(self.detections, TargetQuery("bowl_2", "bowl", 2), 0.5))

    def test_wrong_frame_and_digest_are_rejected(self):
        locator = SegmentationLocator.__new__(SegmentationLocator)
        locator.checkpoint_sha256 = "model"
        locator.threshold = 0.5
        observation = dict(
            frame_id="frame",
            pixel_sha256="pixels",
            checkpoint_sha256="model",
            width=100,
            height=100,
            detections=self.detections,
            captured_at_monotonic=1.0,
        )
        for frame, digest in [("wrong", "pixels"), ("frame", "wrong")]:
            with self.assertRaises(ValueError):
                locator.select(observation, TargetQuery("bowl", "bowl", 0), frame, digest)
        answer = locator.select(observation, TargetQuery("bowl", "bowl", 0), "frame", "pixels")
        self.assertEqual(answer["selection"]["visibility"], "visible")
        self.assertFalse(answer["actionable"])


if __name__ == "__main__":
    unittest.main()
