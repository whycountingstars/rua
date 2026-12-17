import argparse
import json
import os
import time
from pathlib import Path

import torch
from b3_latency import CHECKPOINT, measure, model_layout, write
from b4_cuda import pci_bus_id
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    assert torch.cuda.device_count()==1
    actual=pci_bus_id()
    assert actual.split(':')[1].lower()==args.pci.lower()
    plan=json.loads(args.plan.read_text())
    torch.set_num_threads(4)
    before=time.perf_counter()
    processor=AutoProcessor.from_pretrained(CHECKPOINT,local_files_only=True)
    model,info=Qwen3_5ForConditionalGeneration.from_pretrained(
        model_layout(args.out),local_files_only=True,dtype=torch.bfloat16,
        device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
    fields=['missing_keys','unexpected_keys','mismatched_keys','error_msgs']
    assert not any(info.get(k) for k in fields)
    model.eval()
    model.generation_config=GenerationConfig.from_pretrained(CHECKPOINT,local_files_only=True)
    write(args.out/'load.json',dict(pci=actual,load_s=time.perf_counter()-before,
                                  loading_info=info,cuda_visible_devices=os.environ.get(
                                      'CUDA_VISIBLE_DEVICES')))
    count=0
    with (args.out/'predictions.jsonl').open('x') as handle:
        for index,job in enumerate(plan['jobs']):
            body=dict(job['body'])
            body['messages']=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
                              for m in body['messages']]
            result=dict(packet_id=job['packet_id'],condition=job['condition'],usage=None)
            try:
                result.update(measure(model,processor,body))
                result['warm']=index>=2
            except Exception as exc:
                result['error']=f'{type(exc).__name__}: {exc}'
            handle.write(json.dumps(result)+'\n')
            handle.flush()
            count+=1
            print(json.dumps(dict(index=index,packet_id=job['packet_id'],
                                  condition=job['condition'],latency_s=result.get('latency_s'),
                                  error=result.get('error'))),flush=True)
            if result.get('error'):
                break
    write(args.out/'complete.json',dict(requests=count,expected=len(plan['jobs']),
                                       all_requests_complete=count==len(plan['jobs']),
                                       training=False,robot_actions=0))


if __name__=='__main__':
    main()
