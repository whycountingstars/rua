import unittest
from types import SimpleNamespace

import numpy as np
import torch

from deployment.training.official_part_infer import (
    crop_predictions,
    merge_predictions,
    point_from_mask,
)


class OfficialPartInferenceTests(unittest.TestCase):
    def test_mask_anchor_respects_holes_and_empty_masks(self):
        ring = np.zeros((20, 20), dtype=np.uint8)
        ring[1:19, 1:19] = 1
        ring[5:15, 5:15] = 0
        x, y = point_from_mask(ring)
        self.assertEqual(int(ring[y, x]), 1)
        self.assertIsNone(point_from_mask(np.zeros_like(ring)))
        self.assertEqual(point_from_mask(np.ones((1, 1), dtype=np.uint8)), [0, 0])

    def test_crop_predictions_translate_points_and_keep_predicted_parent(self):
        instances = SimpleNamespace(
            pred_boxes=SimpleNamespace(tensor=torch.tensor([[10.0, 20.0, 30.0, 40.0]])),
            pred_classes=torch.tensor([9]),
            scores=torch.tensor([0.9]),
        )

        class NoResize:
            def get_transform(self, image):
                return self

            def apply_image(self, image):
                return image

        def fake_model(requests):
            request = requests[0]
            self.assertEqual(set(request), {"image", "height", "width"})
            mask = torch.zeros((1, request["height"], request["width"]), dtype=torch.bool)
            mask[0, 4, 5] = True
            result = SimpleNamespace(
                pred_classes=torch.tensor([188]),
                pred_masks=mask,
                pred_boxes=SimpleNamespace(tensor=torch.tensor([[4.0, 3.0, 7.0, 6.0]])),
                scores=torch.tensor([0.8]),
            )
            result.to = lambda device: result
            return [{"instances": result}]

        predictions, calls = crop_predictions(
            fake_model,
            np.zeros((60, 60, 3), dtype=np.uint8),
            {"image_id": 2, "pixel_sha256": "bound-to-input"},
            instances,
            {"bottle:cap": 188},
            {"bottle": 9},
            NoResize(),
        )
        self.assertEqual(calls, 1)
        self.assertEqual(predictions[0]["crop_xyxy"], [7, 17, 33, 43])
        self.assertEqual(predictions[0]["point_xy"], [12, 21])
        self.assertEqual(predictions[0]["parent_bbox_xyxy"], [10, 20, 30, 40])

    def test_nms_is_per_category_and_preserves_highest_confidence(self):
        rows = [
            {"category": "bottle:cap", "confidence": 0.9, "bbox_xyxy": [0, 0, 10, 10]},
            {"category": "bottle:cap", "confidence": 0.8, "bbox_xyxy": [0, 0, 10, 10]},
            {"category": "mug:handle", "confidence": 0.7, "bbox_xyxy": [0, 0, 10, 10]},
        ]
        kept = merge_predictions(rows)
        self.assertEqual(len(kept), 2)
        self.assertEqual({row["confidence"] for row in kept}, {0.9, 0.7})


if __name__ == "__main__":
    unittest.main()
