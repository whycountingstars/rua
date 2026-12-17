import unittest

import torch
from fastvision_head import SpatialQueryHead, decode, point_target, training_loss


class FastVisionHeadTest(unittest.TestCase):
    def test_grid_edges_and_nonvisible_have_distinct_supervision(self):
        self.assertEqual(
            point_target(dict(visibility="visible", anchor_xy_norm=[1, 1]), 2, 3), (5, [1, 1])
        )
        self.assertEqual(point_target(dict(visibility="unknown"), 2, 3), (6, None))
        self.assertEqual(point_target(dict(visibility="absent"), 2, 3), (7, None))

    def test_gradient_does_not_change_frozen_features_and_decode_not_verified(self):
        torch.manual_seed(13)
        features = torch.randn(6, 12)
        original = features.clone()
        model = SpatialQueryHead(12, 8, 4)
        query = torch.randn(8)
        loss = training_loss(
            model, features, query, dict(visibility="visible", anchor_xy_norm=[0.4, 0.6]), 2, 3
        )
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        self.assertTrue(any(p.grad is not None for p in model.parameters()))
        torch.testing.assert_close(features, original)
        answer = decode(model, features, query, 2, 3, "can")
        self.assertFalse(answer["identity_verified"])


if __name__ == "__main__":
    unittest.main()
