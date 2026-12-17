import copy
import unittest

import torch
from adapters import LowRankLinear, adapter_state, enable, restore
from torch import nn


class LowRankAdapterTest(unittest.TestCase):
    def test_initial_output_is_identical_and_optimizer_cannot_mutate_base(self):
        torch.manual_seed(7)
        base = nn.Linear(5, 3)
        original = copy.deepcopy(base.state_dict())
        values = torch.randn(4, 5)
        reference = base(values).detach()
        adapter = LowRankLinear(base, rank=2, alpha=4)
        torch.testing.assert_close(adapter(values), reference)
        optimizer = torch.optim.AdamW([p for p in adapter.parameters() if p.requires_grad], lr=0.01)
        for _ in range(3):
            optimizer.zero_grad()
            adapter(values).square().mean().backward()
            optimizer.step()
        for key in original:
            torch.testing.assert_close(base.state_dict()[key], original[key])
        self.assertFalse(torch.equal(adapter(values), reference))
        enable(adapter, False)
        torch.testing.assert_close(adapter(values), reference)

    def test_save_restore_roundtrip_and_bad_keys_rejected(self):
        model = nn.Sequential(LowRankLinear(nn.Linear(5, 3), rank=2, alpha=4))
        with torch.no_grad():
            model[0].lora_B.normal_()
        state = adapter_state(model)
        values = torch.randn(4, 5)
        reference = model(values).detach()
        with torch.no_grad():
            model[0].lora_B.zero_()
        restore(model, state)
        torch.testing.assert_close(model(values), reference)
        with self.assertRaises(ValueError):
            restore(model, {})


if __name__ == "__main__":
    unittest.main()
