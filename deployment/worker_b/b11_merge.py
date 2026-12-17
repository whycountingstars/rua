import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from b3_latency import CHECKPOINT, measure, model_layout, write
from b4_cuda import pci_bus_id
from b11_adapters import LowRankLinear, attach, restore
from b11_eval import PRIOR, PRIOR_SHA
from b11_merge_math import digest, merged_weight
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    report=dict(status='starting',model_requests=0,robot_actions=0,training=False)
    try:
        assert torch.cuda.device_count()==1
        actual=pci_bus_id()
        assert actual.split(':')[1].lower()==args.pci.lower()
        assert hashlib.sha256(PRIOR.read_bytes()).hexdigest()==PRIOR_SHA
        torch.set_num_threads(4)
        plan=json.loads(args.plan.read_text())
        assert len(plan['jobs'])==32
        started=time.perf_counter()
        processor=AutoProcessor.from_pretrained(CHECKPOINT,local_files_only=True)
        model,info=Qwen3_5ForConditionalGeneration.from_pretrained(
            model_layout(args.out),local_files_only=True,dtype=torch.bfloat16,
            device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
        assert not any(info.get(k) for k in [
            'missing_keys','unexpected_keys','mismatched_keys','error_msgs'])
        model.generation_config=GenerationConfig.from_pretrained(CHECKPOINT,local_files_only=True)
        attach(model,rank=8,alpha=16,last_layers=8)
        restore(model,torch.load(PRIOR,map_location='cpu',weights_only=True))
        model.eval()
        write(args.out/'load.json',dict(pci=actual,load_s=time.perf_counter()-started,
                                       adapter_sha256=PRIOR_SHA,
                                       plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
                                       loading_info=info))
        merged={}
        originals={}
        stats={}
        before=time.perf_counter()
        for name,module in model.named_modules():
            if isinstance(module,LowRankLinear):
                base=module.base.weight.detach().cpu().clone()
                weight,metadata=merged_weight(base,module.lora_A.detach().cpu(),
                                              module.lora_B.detach().cpu(),module.alpha)
                originals[name]=base
                merged[name]=weight
                stats[name]=metadata
        assert len(merged)==50
        identity=hashlib.sha256(json.dumps({n:digest(t) for n,t in merged.items()},sort_keys=True)
                                .encode()).hexdigest()
        write(args.out/'merge_manifest.json',dict(
            formula='BF16(float32(W) + (alpha/rank) * B.float() @ A.float())',
            original_adapter_sha256=PRIOR_SHA,merged_tensor_identity_sha256=identity,
            modules=stats,cpu_merge_s=time.perf_counter()-before,
            artifact='Merged tensors in isolated process memory; per-tensor full SHA retained',
            original_weight_files_modified=False))
        def activate(condition):
            begin=time.perf_counter()
            with torch.no_grad():
                for name in merged:
                    module=model.get_submodule(name)
                    module.base.weight.copy_((originals if condition=='unmerged' else merged)[name])
                    module.enabled=condition=='unmerged'
            torch.cuda.synchronize()
            return time.perf_counter()-begin
        with (args.out/'predictions.jsonl').open('x') as handle:
            for index,job in enumerate(plan['jobs']):
                order=['unmerged','merged'] if index%2==0 else ['merged','unmerged']
                body=dict(job['body'])
                body['messages']=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
                                  for m in body['messages']]
                for condition in order:
                    switch=activate(condition)
                    row=dict(packet_id=job['packet_id'],condition=condition,usage=None,
                             body_sha256=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                                                 ensure_ascii=False).encode())
                             .hexdigest(),adapter_sha256=PRIOR_SHA,
                             merged_tensor_identity_sha256=identity,weight_switch_s=switch)
                    try:
                        row.update(measure(model,processor,body))
                    except Exception as exc:
                        row['error']=f'{type(exc).__name__}: {exc}'
                    handle.write(json.dumps(row)+'\n')
                    handle.flush()
                    report['model_requests']+=1
                    print(json.dumps(dict(index=index,packet_id=row['packet_id'],condition=condition,
                                          latency_s=row.get('latency_s'),error=row.get('error'))),
                          flush=True)
                    if row.get('error'):
                        raise RuntimeError(row['error'])
        activate('unmerged')
        assert all(digest(model.get_submodule(n).base.weight)==stats[n]['original_sha256']
                   for n in originals)
        report.update(status='complete',expected_requests=64,original_memory_restored=True)
    except Exception as exc:
        report.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        write(args.out/'complete.json',report)


if __name__=='__main__':
    main()
