import argparse
import hashlib
import importlib.metadata
import json
import os
import time
from pathlib import Path

import b3_latency
import torch
from b3_latency import measure, model_layout, write
from b4_cuda import pci_bus_id
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    parser.add_argument('--backend',choices=['original','fla'],required=True)
    parser.add_argument('--model',choices=['coder','base'],default='coder')
    parser.add_argument('--limit',type=int)
    parser.add_argument('--noninstrument',action='store_true')
    args=parser.parse_args()
    checkpoint=Path('/home/wangxiaoyu/rua/checkpoints')/(
        'coder4b' if args.model=='coder' else 'B2_qwen35_4b')
    b3_latency.CHECKPOINT=checkpoint
    controls=Path('/home/wangxiaoyu/rua/checkpoints/coder4b')
    args.out.mkdir(exist_ok=False)
    assert torch.cuda.device_count()==1
    actual=pci_bus_id()
    assert actual.split(':')[1].lower()==args.pci.lower()
    plan=json.loads(args.plan.read_text())
    jobs=plan['jobs'][:args.limit] if args.limit else plan['jobs']
    assert jobs
    from transformers.models.qwen3_5 import modeling_qwen3_5 as implementation

    functions={name:getattr(implementation,name) is not None for name in [
        'causal_conv1d_fn','causal_conv1d_update','chunk_gated_delta_rule',
        'fused_recurrent_gated_delta_rule','FusedRMSNormGated']}
    assert functions['chunk_gated_delta_rule']==(args.backend=='fla')
    versions={name:importlib.metadata.version(name)
              for name in ['torch','transformers','triton']}
    torch.set_num_threads(4)
    before=time.perf_counter()
    processor=AutoProcessor.from_pretrained(controls,local_files_only=True)
    layout=model_layout(args.out) if args.model=='coder' else checkpoint
    model,info=Qwen3_5ForConditionalGeneration.from_pretrained(
        layout,local_files_only=True,dtype=torch.bfloat16,
        device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
    assert not any(info.get(k) for k in [
        'missing_keys','unexpected_keys','mismatched_keys','error_msgs'])
    model.eval()
    model.generation_config=GenerationConfig.from_pretrained(controls,local_files_only=True)
    control_files={name:hashlib.sha256((controls/name).read_bytes()).hexdigest()
                   for name in ['generation_config.json','tokenizer.json','chat_template.jinja']}
    if args.model=='base':
        assert hashlib.sha256((checkpoint/'tokenizer.json').read_bytes()).hexdigest()==(
            control_files['tokenizer.json'])
    write(args.out/'load.json',dict(pci=actual,load_s=time.perf_counter()-before,
                                  backend=args.backend,functions=functions,versions=versions,
                                  model=args.model,checkpoint=str(checkpoint),
                                  controls_path=str(controls),control_sha256=control_files,
                                  eos_token_id=model.generation_config.eos_token_id,
                                  loading_info=info,cuda_visible_devices=os.environ.get(
                                      'CUDA_VISIBLE_DEVICES'),
                                  plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest()))
    count=errors=0
    with (args.out/'predictions.jsonl').open('x') as handle:
        for index,job in enumerate(jobs):
            body=dict(job['body'])
            body['messages']=[dict(role=m['role'],content=[dict(type='text',text=m['content'])])
                              if isinstance(m['content'],str) else m for m in body['messages']]
            result=dict(packet_id=job['packet_id'],condition=job['condition'],
                        backend=args.backend,instrumented=not args.noninstrument,usage=None,
                        body_sha256=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                                            ensure_ascii=False).encode()).hexdigest())
            try:
                result.update(measure(model,processor,body,instrument=not args.noninstrument))
                result['warm']=index>=3
            except Exception as exc:
                result['error']=f'{type(exc).__name__}: {exc}'
                errors+=1
            handle.write(json.dumps(result)+'\n')
            handle.flush()
            count+=1
            print(json.dumps(dict(index=index,packet_id=job['packet_id'],
                                  condition=job['condition'],latency_s=result.get('latency_s'),
                                  error=result.get('error'))),flush=True)
            if errors:
                break
    write(args.out/'complete.json',dict(requests=count,expected=len(jobs),errors=errors,
                                       all_requests_complete=count==len(jobs) and not errors,
                                       training=False,robot_actions=0))


if __name__=='__main__':
    main()
