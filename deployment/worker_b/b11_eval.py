import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from b3_latency import CHECKPOINT, measure, model_layout, write
from b4_cuda import pci_bus_id
from b11_adapters import attach, restore
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration

PRIOR=Path('/home/wangxiaoyu/rua/worker_b10/B10_train_20261204_r1/output/adapter_final.pt')
PRIOR_SHA='e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5'


def predict_pair(model,processor,jobs,prior,candidate,out,prior_sha,candidate_sha):
    count=0
    with (out/'predictions.jsonl').open('x') as handle:
        for index,job in enumerate(jobs):
            options=[('prior',prior,prior_sha),('candidate',candidate,candidate_sha)]
            if index%2:
                options.reverse()
            digest=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                            ensure_ascii=False).encode()).hexdigest()
            body=dict(job['body'])
            body['messages']=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
                              for m in body['messages']]
            for condition,state,identity in options:
                before=time.perf_counter()
                restore(model,state)
                torch.cuda.synchronize()
                restore_s=time.perf_counter()-before
                model.eval()
                row=dict(packet_id=job['packet_id'],condition=condition,body_sha256=digest,
                         adapter_sha256=identity,adapter_enabled=True,usage=None,
                         adapter_restore_s=restore_s)
                try:
                    row.update(measure(model,processor,body))
                except Exception as exc:
                    row['error']=f'{type(exc).__name__}: {exc}'
                handle.write(json.dumps(row)+'\n')
                handle.flush()
                count+=1
                print(json.dumps(dict(index=index,packet_id=row['packet_id'],condition=condition,
                                      latency_s=row.get('latency_s'),error=row.get('error'))),flush=True)
                if row.get('error'):
                    raise RuntimeError(row['error'])
    return count


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--adapter',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    report=dict(status='starting',model_requests=0,robot_actions=0)
    try:
        assert torch.cuda.device_count()==1
        actual=pci_bus_id()
        assert actual.split(':')[1].lower()==args.pci.lower()
        assert hashlib.sha256(PRIOR.read_bytes()).hexdigest()==PRIOR_SHA
        torch.set_num_threads(4)
        plan=json.loads(args.plan.read_text())
        started=time.perf_counter()
        processor=AutoProcessor.from_pretrained(CHECKPOINT,local_files_only=True)
        model,info=Qwen3_5ForConditionalGeneration.from_pretrained(
            model_layout(args.out),local_files_only=True,dtype=torch.bfloat16,
            device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
        assert not any(info.get(k) for k in [
            'missing_keys','unexpected_keys','mismatched_keys','error_msgs'])
        model.generation_config=GenerationConfig.from_pretrained(CHECKPOINT,local_files_only=True)
        attach(model,rank=8,alpha=16,last_layers=8)
        prior=torch.load(PRIOR,map_location='cpu',weights_only=True)
        candidate=torch.load(args.adapter,map_location='cpu',weights_only=True)
        identity=hashlib.sha256(args.adapter.read_bytes()).hexdigest()
        write(args.out/'load.json',dict(pci=actual,load_s=time.perf_counter()-started,
                                       prior_sha256=PRIOR_SHA,candidate_sha256=identity,
                                       plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
                                       loading_info=info))
        report['model_requests']=predict_pair(model,processor,plan['jobs'],prior,candidate,
                                               args.out,PRIOR_SHA,identity)
        report.update(status='complete',expected_requests=2*len(plan['jobs']))
    except Exception as exc:
        report.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        write(args.out/'complete.json',report)


if __name__=='__main__':
    main()
