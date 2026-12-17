import json

import torch


def supervised(processor,body,answer,max_length):
    messages=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
              if isinstance(m['content'],str) else m for m in body['messages']]
    batch=processor.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,
                                        return_dict=True,return_tensors='pt',enable_thinking=False)
    batch.pop('mm_token_type_ids',None)
    prefix=batch['input_ids'].shape[-1]
    text=json.dumps(answer,separators=(',',':'),ensure_ascii=False)+'<|im_end|>'
    suffix=torch.tensor([processor.tokenizer.encode(text,add_special_tokens=False)])
    batch['input_ids']=torch.cat([batch['input_ids'],suffix],dim=1)
    assert batch['input_ids'].shape[-1]<=max_length,'Context exceeds frozen bound'
    batch['attention_mask']=torch.ones_like(batch['input_ids'])
    labels=batch['input_ids'].clone()
    labels[:,:prefix]=-100
    assert (labels!=-100).sum()==suffix.numel() and prefix>0
    batch['labels']=labels
    return batch,prefix
