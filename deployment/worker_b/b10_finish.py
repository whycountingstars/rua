import ast
import hashlib
import json
import math
import re
from pathlib import Path

import matplotlib
import torch

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT=Path(__file__).resolve().parents[2]


def read(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def main():
    train=ROOT/'runs/B10_train_20261204_r1'
    evaluation=ROOT/'runs/B10_eval_20261204_r1'
    out=ROOT/'runs/B10_final_review_20261204'
    out.mkdir(exist_ok=False)
    complete=json.loads((train/'complete.json').read_text())
    assert complete['status']=='complete' and complete['optimizer_steps']==100
    config=json.loads((train/'adapter_config.json').read_text())
    steps=read(train/'training.jsonl')
    assert [r['step'] for r in steps]==list(range(1,101))
    assert all(math.isfinite(r['loss']) and math.isfinite(r['grad_norm']) for r in steps)
    assert all(0<t['supervised']<t['input']<=256 for r in steps for t in r['tokens'])
    assert all('language_model.layers.' in t and 'visual' not in t for t in config['targets'])
    assert config['rank']==8 and config['alpha']==16 and config['last_layers']==8
    adapter=ROOT/'runs/B10_adapter_20261204/adapter_final.pt'
    weights=torch.load(adapter,map_location='cpu',weights_only=True)
    assert set(weights)==set(config['trainable_names'])
    assert all(torch.isfinite(t).all() for t in weights.values())
    assert hashlib.sha256(adapter.read_bytes()).hexdigest()==(
        complete['adapter_sha256'])
    sequence=json.loads((train/'sample_order.json').read_text())
    assert len(sequence)==400 and len({r['sample_id'] for r in sequence})==400
    assert {r['epoch'] for r in sequence}=={0}
    raw_rows=read(train/'predictions.jsonl')+read(evaluation/'predictions.jsonl')
    assert len(raw_rows)==438
    assert all(r['generated_ids']==r['streamed_ids'] for r in raw_rows)
    assert all(r.get('usage') and not r.get('error') for r in raw_rows)
    plan=json.loads((ROOT/'runs/B10_frozen_eval_20261204/'
                     'evaluation_with_regression_plan.json').read_text())
    lookup={(r['packet_id'],r['condition']):r for r in read(evaluation/'predictions.jsonl')}
    assert len(lookup)==len(plan['jobs'])*2
    for job in plan['jobs']:
        digest=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                        ensure_ascii=False).encode()).hexdigest()
        for condition in ['baseline','adapter']:
            row=lookup[job['packet_id'],condition]
            assert row['body_sha256']==digest
            assert row['adapter_enabled']==(condition=='adapter')
            assert row['adapter_sha256']==complete['adapter_sha256']
    reports={name:json.loads((ROOT/'runs'/folder/'summary.json').read_text()) for name,folder in [
        ('validation','B10_validation_evaluation_20261204'),
        ('evaluation','B10_eval_evaluation_20261204')]}
    summaries=reports['validation']['summary']|reports['evaluation']['summary']
    accounting=dict(
        inference_requests=len(raw_rows),usage_missing=0,
        inference_usage={k:sum(r['usage'][k] for r in raw_rows) for k in [
            'prompt_tokens','completion_tokens','total_tokens']},
        training_forward_tokens=sum(t['input'] for r in steps for t in r['tokens']),
        training_supervised_tokens=sum(t['supervised'] for r in steps for t in r['tokens']),
        train_s=complete['train_s'],train_steps=100,micro_batches=400,
        unique_train_examples=400,available_train_examples=464,
        peak_training_mib=max(r['peak_allocated_mib'] for r in steps),
        generation_non_eos=sum(r['generated_ids'][-1] not in [248046,248044] for r in raw_rows),
        output_limits=sum(r['output_limit_hit'] for r in raw_rows),
        gpt_requests=0,robot_actions=0,
        warning='Training tokens are not language API billed tokens; setup/SSH/agent time excluded')
    (out/'accounting.json').write_text(json.dumps(accounting,indent=2))
    table=['| Packet | Condition | Raw output |','|---|---|---|']
    for row in raw_rows:
        text=row['raw'].replace('\n',' ').replace('|','&#124;')
        table.append(f"| {row['packet_id']} | {row['condition']} | `{text}` |")
    (out/'all_responses.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    fig,axes=plt.subplots(1,3,figsize=(12,4))
    axes[0].plot([r['step'] for r in steps],[r['loss'] for r in steps])
    axes[0].set(xlabel='Optimizer step',ylabel='Assistant loss',title='Training diagnostic')
    labels=list(summaries)
    for condition,offset in [('baseline',-.18),('adapter',.18)]:
        axes[1].bar([j+offset for j in range(len(labels))],
                    [100*summaries[s][condition]['accuracy'] for s in labels],
                    width=.36,label=condition)
    axes[1].set(xticks=list(range(len(labels))),xticklabels=labels,ylim=(0,105),
                ylabel='Entity exact accuracy (%)',title='Fixed step100 candidate')
    axes[1].legend()
    for condition,offset in [('baseline',-.18),('adapter',.18)]:
        axes[2].bar([j+offset for j in range(len(labels))],
                    [summaries[s][condition]['latency_s']['p50'] for s in labels],
                    width=.36,label=condition)
    axes[2].set(xticks=list(range(len(labels))),xticklabels=labels,ylabel='Request seconds',
                title='Same hardware; synchronized timing')
    fig.suptitle('B10: instruction entity task; no robot actions or task success measured')
    fig.tight_layout()
    fig.savefig(out/'comparison.png',dpi=160)
    plt.close(fig)
    probe=json.loads((ROOT/'runs/B10_final_remote_probe_20261204.json').read_text())
    assert probe['exit']==0 and 'B10_PROCESSES []' in probe['output']
    assert 'no server running' in probe['output']
    paths=list((ROOT/'deployment/worker_b').glob('b10*.py'))
    for path in paths:
        ast.parse(path.read_text(encoding='utf-8'))
    checks=dict(source_ast=len(paths),training_steps=100,training_tokens_bounded=True,
                adapter_shape_keys_finite_and_sha=True,evaluation_body_sha_toggle=True,
                inference_ids_and_usage=True,inference_requests=438,remote_released=True)
    links=0
    for path in [ROOT/'docs/research/B/report-20261204-package10.md',
                 ROOT/'deployment/worker_b/B10-README.md']:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' not in target and not target.startswith('#'):
                assert (path.parent/target).resolve().exists(),(path,target)
                links+=1
    checks['document_links']=links
    (out/'validation.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(dict(accounting=accounting,validation=checks),indent=2))


if __name__=='__main__':
    main()
