import unittest

import torch

from deployment.training.part_point_refiner import correctness_targets, point_mass_loss


class PointLossTests(unittest.TestCase):
    def test_outside_peak_has_larger_loss_and_gradient_moves_inside(self):
        target = torch.tensor([[[1.0, 0.0], [0.0, 0.0]]])
        inside = torch.tensor([[[4.0, 0.0], [0.0, 0.0]]])
        outside = torch.tensor([[[0.0, 4.0], [0.0, 0.0]]], requires_grad=True)
        yes = torch.ones(1)
        self.assertLess(
            float(point_mass_loss(inside, target, yes)),
            float(point_mass_loss(outside, target, yes)),
        )
        point_mass_loss(outside, target, yes).backward()
        self.assertLess(float(outside.grad[0, 0, 0]), 0)
        self.assertGreater(float(outside.grad[0, 0, 1]), 0)
        self.assertEqual(correctness_targets(inside, target, yes).tolist(), [1.0])
        self.assertEqual(correctness_targets(outside, target, yes).tolist(), [0.0])

    def test_negatives_and_empty_regions_do_not_make_nonfinite_loss(self):
        logits = torch.randn(2, 2, 2, requires_grad=True)
        mask = torch.zeros_like(logits)
        loss = point_mass_loss(logits, mask, torch.tensor([0.0, 1.0]))
        self.assertTrue(torch.isfinite(loss))
        loss.backward()
        self.assertTrue(torch.isfinite(logits.grad).all())
        self.assertEqual(correctness_targets(logits, mask, torch.ones(2)).tolist(), [0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
