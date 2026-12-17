import unittest

import torch
from b11_adapters import LowRankLinear, adapter_state, restore


class AdapterStateSwitch(unittest.TestCase):
    def test_prior_candidate_restore_preserves_base(self):
        model=torch.nn.Sequential(LowRankLinear(torch.nn.Linear(3,2),rank=2,alpha=4))
        prior=adapter_state(model)
        candidate={k:t.clone() for k,t in prior.items()}
        candidate['0.lora_B'].fill_(1)
        base=model[0].base.weight.detach().clone()
        x=torch.ones(1,3)
        restore(model,prior)
        a=model(x).detach().clone()
        restore(model,candidate)
        b=model(x).detach().clone()
        restore(model,prior)
        self.assertFalse(torch.equal(a,b))
        self.assertTrue(torch.equal(a,model(x)))
        self.assertTrue(torch.equal(base,model[0].base.weight))
        self.assertTrue(all(torch.equal(t,prior[n]) for n,t in adapter_state(model).items()))

    def test_wrong_adapter_keys_and_shapes_rejected(self):
        model=torch.nn.Sequential(LowRankLinear(torch.nn.Linear(3,2),rank=2,alpha=4))
        state=adapter_state(model)
        with self.assertRaises(ValueError):
            restore(model,{'unexpected':torch.ones(1)})
        state['0.lora_A']=torch.ones(2,4)
        with self.assertRaises(ValueError):
            restore(model,state)


if __name__=='__main__':
    unittest.main()
