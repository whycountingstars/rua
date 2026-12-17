import json
import unittest

import torch
from b10_adapters import LowRankLinear
from b10_batch import supervised


class Tokenizer:
    def encode(self,text,add_special_tokens=False):
        return [ord(c) for c in text]


class Processor:
    tokenizer=Tokenizer()

    def apply_chat_template(self,messages,**kwargs):
        text=json.dumps(messages,sort_keys=True)
        return dict(input_ids=torch.tensor([[ord(c) for c in text]]))


class TrainingContract(unittest.TestCase):
    def test_assistant_only_and_label_independence(self):
        body=dict(messages=[dict(role='system',content='Extract'),
                            dict(role='user',content='Move cup')])
        left,prefix=supervised(Processor(),body,dict(targets=['cup']),1000)
        right,other=supervised(Processor(),body,dict(targets=['bowl']),1000)
        self.assertEqual(prefix,other)
        self.assertTrue(torch.equal(left['input_ids'][:,:prefix],right['input_ids'][:,:prefix]))
        self.assertTrue((left['labels'][:,:prefix]==-100).all())
        self.assertTrue(torch.equal(left['labels'][:,prefix:],left['input_ids'][:,prefix:]))
        with self.assertRaises(AssertionError):
            supervised(Processor(),body,dict(targets=['cup']),3)

    def test_adapter_base_frozen_and_toggle(self):
        base=torch.nn.Linear(3,2)
        layer=LowRankLinear(base,rank=2,alpha=4)
        values=torch.ones(1,3)
        original=base(values).detach()
        self.assertTrue(torch.equal(original,layer(values)))
        optimizer=torch.optim.SGD([layer.lora_A,layer.lora_B],lr=.1)
        layer(values).sum().backward()
        self.assertIsNone(base.weight.grad)
        optimizer.step()
        self.assertFalse(torch.equal(original,layer(values)))
        layer.enabled=False
        self.assertTrue(torch.equal(original,layer(values)))


if __name__=='__main__':
    unittest.main()
