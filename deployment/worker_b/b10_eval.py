import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from b3_latency import CHECKPOINT, measure, model_layout, write
from b4_cuda import pci_bus_id
from b10_adapters import attach, enable, restore
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--adapter',type=Path)
    parser.add_argument('--pci',required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    result=dict(status='starting',model_requests=0,robot_actions=0,training=False)
    try:
        assert torch.cuda.device_count()==1
        actual=pci_bus_id()
        assert actual.split(':')[1].lower()==args.pci.lower()
        torch.set_num_threads(4)
        plan=json.loads(args.plan.read_text())
        started=time.perf_counter()
        processor=AutoProcessor.from_pretrained(CHECKPOINT,local_files_only=True)
        model,loading=Qwen3_5ForConditionalGeneration.from_pretrained(
            model_layout(args.out),local_files_only=True,dtype=torch.bfloat16,
            device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
        assert not any(loading.get(k) for k in [
            'missing_keys','unexpected_keys','mismatched_keys','error_msgs'])
        model.generation_config=GenerationConfig.from_pretrained(CHECKPOINT,local_files_only=True)
        if args.adapter:
            attach(model,rank=8,alpha=16,last_layers=8)
            restore(model,torch.load(args.adapter,map_location='cpu',weights_only=True))
        model.eval()
        adapter_sha=hashlib.sha256(args.adapter.read_bytes()).hexdigest() if args.adapter else None
        write(args.out/'load.json',dict(pci=actual,load_s=time.perf_counter()-started,
                                       adapter_sha256=adapter_sha,
                                       plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
                                       loading_info=loading))
        conditions=[('baseline',False),('adapter',True)] if args.adapter else [('baseline',False)]
        with (args.out/'predictions.jsonl').open('x') as handle:
            for index,job in enumerate(plan['jobs']):
                body=dict(job['body'])
                body['messages']=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
                                  for m in body['messages']]
                ordered=conditions if index%2==0 else conditions[::-1]
                for condition,active in ordered:
                    if args.adapter:
                        enable(model,active)
                    row=dict(packet_id=job['packet_id'],condition=condition,
                             source_condition=job['condition'],usage=None,
                             adapter_enabled=active,adapter_sha256=adapter_sha,
                             body_sha256=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                                                 ensure_ascii=False).encode())
                             .hexdigest())
                    try:
                        row.update(measure(model,processor,body))
                    except Exception as exc:
                        row['error']=f'{type(exc).__name__}: {exc}'
                    handle.write(json.dumps(row)+'\n')
                    handle.flush()
                    result['model_requests']+=1
                    print(json.dumps(dict(index=index,packet_id=row['packet_id'],condition=condition,
                                          latency_s=row.get('latency_s'),error=row.get('error'))),
                          flush=True)
                    if row.get('error'):
                        raise RuntimeError(row['error'])
        result.update(status='complete',expected_requests=len(plan['jobs'])*len(conditions))
    except Exception as exc:
        result.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        write(args.out/'complete.json',result)


if __name__=='__main__':
    main()
