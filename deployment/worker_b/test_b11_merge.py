import unittest

import torch
from b11_adapters import LowRankLinear
from b11_merge_math import merged_weight


class MergeFormula(unittest.TestCase):
    def test_float32_formula_and_base_unchanged(self):
        torch.manual_seed(11)
        layer=LowRankLinear(torch.nn.Linear(7,5),rank=3,alpha=6)
        with torch.no_grad():
            layer.lora_B.normal_()
        base=layer.base.weight.detach().clone()
        values=torch.randn(4,7)
        merged,stats=merged_weight(base,layer.lora_A,layer.lora_B,6)
        actual=torch.nn.functional.linear(values,merged,layer.base.bias)
        self.assertTrue(torch.allclose(actual,layer(values),atol=2e-6))
        self.assertTrue(torch.equal(layer.base.weight,base))
        self.assertGreater(stats['changed_elements'],0)

    def test_bfloat16_rounding_has_observable_difference(self):
        base=torch.tensor([[1.]],dtype=torch.bfloat16)
        a=torch.tensor([[.001]])
        b=torch.tensor([[1.]])
        merged,stats=merged_weight(base,a,b,1)
        self.assertEqual(merged.item(),1)
        self.assertGreater(stats['rounding_abs_max'],0)
        self.assertEqual(stats['changed_elements'],0)
        scalar=LowRankLinear(torch.nn.Linear(1,1,bias=False,dtype=torch.bfloat16),
                             rank=1,alpha=1)
        with torch.no_grad():
            scalar.base.weight.fill_(1)
            scalar.lora_A.fill_(.003)
            scalar.lora_B.fill_(1)
        weight,_=merged_weight(scalar.base.weight,scalar.lora_A,scalar.lora_B,1)
        x=torch.tensor([[3.]],dtype=torch.bfloat16)
        self.assertEqual(scalar(x).item(),3.015625)
        self.assertEqual(torch.nn.functional.linear(x,weight).item(),3.)
        torch.manual_seed(93)
        layer=LowRankLinear(torch.nn.Linear(7,5,dtype=torch.bfloat16),rank=3,alpha=6)
        with torch.no_grad():
            layer.lora_B.normal_(std=.2)
        values=torch.randn(4,7,dtype=torch.bfloat16)
        merged,_=merged_weight(layer.base.weight,layer.lora_A,layer.lora_B,6)
        fused=torch.nn.functional.linear(values,merged,layer.base.bias)
        self.assertFalse(torch.equal(layer(values),fused))

    def test_bad_shape_and_nonfinite_rejected(self):
        with self.assertRaises(AssertionError):
            merged_weight(torch.ones(2,3),torch.ones(2,4),torch.ones(2,2),4)
        with self.assertRaises(AssertionError):
            merged_weight(torch.ones(2,3),torch.full((2,3),float('nan')),torch.ones(2,2),4)


if __name__=='__main__':
    unittest.main()
