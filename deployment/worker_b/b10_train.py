import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from b3_latency import CHECKPOINT, measure, model_layout, write
from b4_cuda import pci_bus_id
from b10_adapters import adapter_state, attach, enable, restore
from b10_batch import supervised
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def read_rows(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    parser.add_argument('--seq',type=int,default=256,choices=[256,192])
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    started=time.perf_counter()
    result=dict(status='starting',optimizer_steps=0,model_requests=0,robot_actions=0,
                checkpoint_selection='Fixed step100; no test selection',seq=args.seq)
    try:
        assert torch.cuda.device_count()==1
        actual=pci_bus_id()
        assert actual.split(':')[1].lower()==args.pci.lower()
        random.seed(20261204)
        np.random.seed(20261204)
        torch.manual_seed(20261204)
        torch.set_num_threads(4)
        plan=json.loads((args.data/'plan.json').read_text())
        training=read_rows(args.data/'train.jsonl')
        validation=read_rows(args.data/'validation.jsonl')
        write(args.out/'input_receipt.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                           for p in args.data.iterdir() if p.is_file()})
        processor=AutoProcessor.from_pretrained(CHECKPOINT,local_files_only=True)
        model,loading=Qwen3_5ForConditionalGeneration.from_pretrained(
            model_layout(args.out),local_files_only=True,dtype=torch.bfloat16,
            device_map='cuda:0',attn_implementation='sdpa',output_loading_info=True)
        assert not any(loading.get(k) for k in [
            'missing_keys','unexpected_keys','mismatched_keys','error_msgs'])
        model.generation_config=GenerationConfig.from_pretrained(CHECKPOINT,local_files_only=True)
        targets=attach(model,rank=8,alpha=16,last_layers=8)
        assert all('language_model.layers.' in n and 'visual' not in n for n in targets)
        trainable=[p for p in model.parameters() if p.requires_grad]
        names=[n for n,p in model.named_parameters() if p.requires_grad]
        assert all(n.endswith(('lora_A','lora_B')) for n in names)
        write(args.out/'adapter_config.json',dict(
            format='manual LowRankLinear; b10_adapters.py required',rank=8,alpha=16,dropout=0,
            last_layers=8,targets=targets,trainable_names=names,
            trainable_parameters=sum(p.numel() for p in trainable),pci=actual,
            load_s=time.perf_counter()-started,loading_info=loading,
            versions=dict(torch=torch.__version__,cuda=torch.version.cuda),
            cuda_visible_devices=os.environ.get('CUDA_VISIBLE_DEVICES'),plan=plan))
        batches=[]
        for row in training:
            body=dict(messages=[m for m in row['messages'] if m['role']!='assistant'])
            answer=json.loads(next(m['content'] for m in row['messages']
                                   if m['role']=='assistant'))
            batch,prefix=supervised(processor,body,answer,args.seq)
            batches.append((row,batch,prefix))
        optimizer=torch.optim.AdamW(trainable,lr=1e-4,weight_decay=.01)
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
        model.config.use_cache=False
        initial={n:t.clone() for n,t in adapter_state(model).items()}
        optimizer.zero_grad(set_to_none=True)
        order=[]
        epoch=0
        while len(order)<400:
            indices=list(range(len(batches)))
            random.Random(20261204+epoch).shuffle(indices)
            order.extend((epoch,i) for i in indices)
            epoch+=1
        write(args.out/'sample_order.json',[dict(epoch=e,sample_id=batches[i][0]['sample_id'])
                                             for e,i in order[:400]])
        train_start=time.perf_counter()
        torch.cuda.reset_peak_memory_stats()
        with (args.out/'training.jsonl').open('x') as log:
            for step in range(100):
                if time.perf_counter()-train_start>=1800:
                    raise TimeoutError('Training wall budget reached before fixed step100')
                model.train()
                values=[]
                tokens=[]
                before=time.perf_counter()
                for micro in range(4):
                    _,index=order[step*4+micro]
                    _,cpu,prefix=batches[index]
                    batch={k:v.to(model.device) for k,v in cpu.items()}
                    loss=model(**batch,use_cache=False).loss
                    assert torch.isfinite(loss),'Nonfinite loss'
                    (loss/4).backward()
                    values.append(float(loss.detach()))
                    tokens.append(dict(input=cpu['input_ids'].numel(),
                                       supervised=cpu['input_ids'].numel()-prefix))
                norm=torch.nn.utils.clip_grad_norm_(trainable,1.)
                assert torch.isfinite(norm),'Nonfinite gradient'
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                entry=dict(step=step+1,loss=float(np.mean(values)),grad_norm=float(norm),
                           tokens=tokens,wall_s=time.perf_counter()-before,
                           peak_allocated_mib=torch.cuda.max_memory_allocated()/2**20)
                log.write(json.dumps(entry)+'\n')
                log.flush()
                result['optimizer_steps']=step+1
                print(json.dumps(dict(event='train',**entry)),flush=True)
        final=adapter_state(model)
        assert any(not torch.equal(t,initial[n]) for n,t in final.items())
        torch.save(final,args.out/'adapter_final.pt')
        restore(model,torch.load(args.out/'adapter_final.pt',weights_only=True))
        assert all(torch.equal(t,adapter_state(model)[n]) for n,t in final.items())
        result.update(status='trained',train_s=time.perf_counter()-train_start,
                      adapter_sha256=hashlib.sha256((args.out/'adapter_final.pt').read_bytes()).hexdigest())
        write(args.out/'training_complete.json',result)
        model.gradient_checkpointing_disable()
        model.config.use_cache=True
        model.eval()
        requests=0
        with (args.out/'predictions.jsonl').open('x') as handle:
            for split,records in [('validation',validation)]:
                for row in records:
                    for condition,active in [('baseline',False),('adapter',True)]:
                        enable(model,active)
                        entry=dict(sample_id=row['sample_id'],packet_id=row['sample_id'],
                                   split=split,condition=condition,usage=None)
                        try:
                            body=dict(messages=[dict(role=m['role'],content=[dict(
                                type='text',text=m['content'])]) for m in row['messages']
                                if m['role']!='assistant'],max_tokens=96)
                            entry.update(measure(model,processor,body))
                        except Exception as exc:
                            entry['error']=f'{type(exc).__name__}: {exc}'
                        handle.write(json.dumps(entry)+'\n')
                        handle.flush()
                        requests+=1
                        result['model_requests']=requests
                        print(json.dumps(dict(event='predict',sample_id=row['sample_id'],
                                              split=split,condition=condition,
                                              latency_s=entry.get('latency_s'),
                                              error=entry.get('error'))),flush=True)
                        if entry.get('error'):
                            raise RuntimeError(entry['error'])
        result.update(status='complete',expected_requests=2*len(validation))
    except Exception as exc:
        result.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        result['total_wall_s']=time.perf_counter()-started
        write(args.out/'complete.json',result)
        print(json.dumps(result),flush=True)


if __name__=='__main__':
    main()
