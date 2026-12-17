import ast
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

import matplotlib
import torch

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))


def rows(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def main():
    out=ROOT/'runs/B11_final_review_20261204'
    out.mkdir(exist_ok=False)
    train=ROOT/'runs/B11_train_20261204_r1'
    evaluate=ROOT/'runs/B11_eval_20261204_r1'
    merge=ROOT/'runs/B11_merge_20261204_r1'
    complete=json.loads((train/'complete.json').read_text())
    assert complete['status']=='complete' and complete['optimizer_steps']==100
    steps=rows(train/'training.jsonl')
    assert [r['step'] for r in steps]==list(range(1,101))
    assert all(math.isfinite(r['loss']) and math.isfinite(r['grad_norm']) for r in steps)
    sequence=json.loads((train/'sample_order.json').read_text())
    assert len(sequence)==400 and len({r['sample_id'] for r in sequence})==400
    assert {r['epoch'] for r in sequence}=={0}
    training=rows(ROOT/'runs/B11_training_bundle_20261204/train.jsonl')
    indices=list(range(len(training)))
    random.Random(20261204).shuffle(indices)
    assert [r['sample_id'] for r in sequence]==[training[i]['sample_id'] for i in indices]
    config=json.loads((train/'adapter_config.json').read_text())
    prior_sha='e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5'
    assert config['prior_sha256']==prior_sha
    artifact=ROOT/'runs/B11_adapter_20261204/adapter_final.pt'
    previous=ROOT/'runs/B10_adapter_20261204/adapter_final.pt'
    assert hashlib.sha256(previous.read_bytes()).hexdigest()==prior_sha
    assert hashlib.sha256(artifact.read_bytes()).hexdigest()==complete['adapter_sha256']
    state=torch.load(artifact,map_location='cpu',weights_only=True)
    prior_state=torch.load(previous,map_location='cpu',weights_only=True)
    assert set(state)==set(config['trainable_names'])
    assert set(state)==set(prior_state)
    assert all(t.shape==prior_state[n].shape for n,t in state.items())
    assert sum(t.numel() for t in state.values())==config['trainable_parameters']==3809280
    assert all(torch.isfinite(t).all() for t in state.values())
    manifests=json.loads((merge/'merge_manifest.json').read_text())
    assert len(manifests['modules'])==50
    merged_identity=hashlib.sha256(json.dumps(
        {n:m['merged_sha256'] for n,m in manifests['modules'].items()},sort_keys=True)
        .encode()).hexdigest()
    assert merged_identity==manifests['merged_tensor_identity_sha256']
    assert json.loads((merge/'complete.json').read_text())['original_memory_restored']
    from package11_score import validate_inputs

    original='e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5'
    validation_rows=rows(train/'predictions.jsonl')
    validation_plan=json.loads((ROOT/'runs/A_entity_20261204_package11_data_v3/'
                               'validation_plan.json').read_text())
    validate_inputs(validation_plan,validation_rows,['prior','candidate'],
                    dict(prior=original,candidate=complete['adapter_sha256']))
    inputs=json.loads((ROOT/'runs/B11_frozen_plans_20261204/evaluation_plan.json').read_text())
    eval_rows=rows(evaluate/'predictions.jsonl')
    validate_inputs(inputs,eval_rows,['prior','candidate'],
                    dict(prior=original,candidate=complete['adapter_sha256']))
    inputs=json.loads((ROOT/'runs/B11_frozen_plans_20261204/merge_plan.json').read_text())
    merge_rows=rows(merge/'predictions.jsonl')
    validate_inputs(inputs,merge_rows,['unmerged','merged'],dict(unmerged=original,merged=original))
    assert all(r['merged_tensor_identity_sha256']==merged_identity for r in merge_rows)
    all_rows=validation_rows+eval_rows+merge_rows
    assert len(all_rows)==634
    assert all(r['generated_ids']==r['streamed_ids'] and r.get('usage') for r in all_rows)
    report=dict(inference_requests=634,inference_usage={k:sum(r['usage'][k] for r in all_rows)
                for k in ['prompt_tokens','completion_tokens','total_tokens']},
                training_processed_tokens=sum(t['input'] for r in steps for t in r['tokens']),
                training_supervised_tokens=sum(t['supervised'] for r in steps for t in r['tokens']),
                train_s=complete['train_s'],train_steps=100,microbatches=400,
                peak_training_mib=max(r['peak_allocated_mib'] for r in steps),
                model_load_s=dict(training=config['load_s'],
                    evaluation=json.loads((evaluate/'load.json').read_text())['load_s'],
                    merge=json.loads((merge/'load.json').read_text())['load_s']),
                adapter_restore_s=sum(r.get('adapter_restore_s',0) for r in all_rows),
                merge_weight_switch_s=sum(r.get('weight_switch_s',0) for r in all_rows),
                merge_cpu_s=manifests['cpu_merge_s'],
                request_model_wall_s=sum(r['latency_s'] for r in all_rows),
                usage_missing=sum(not r.get('usage') for r in all_rows),
                non_eos=sum(r['generated_ids'][-1] not in [248046,248044] for r in all_rows),
                output_limits=sum(r['output_limit_hit'] for r in all_rows),
                inference_errors=sum(bool(r.get('error')) for r in all_rows),
                training_checkpoint_selection='Fixed final100; no test-based selection',
                gpt_requests=0,robot_actions=0,
                scope='Setup/load/SSH/agent/robot time distinct from model request wall')
    pairs={r['packet_id']:{} for r in merge_rows}
    for r in merge_rows:
        pairs[r['packet_id']][r['condition']]=r
    report['merge_consistency']=dict(
        raw_identical=sum(p['unmerged']['raw']==p['merged']['raw'] for p in pairs.values()),
        token_ids_identical=sum(p['unmerged']['generated_ids']==p['merged']['generated_ids']
                                for p in pairs.values()),total_pairs=len(pairs),
        changed_weight_elements=sum(m['changed_elements'] for m in manifests['modules'].values()),
        merged_tensor_identity_sha256=merged_identity)
    (out/'accounting.json').write_text(json.dumps(report,indent=2))
    table=['| Packet | Condition | Raw response |','|---|---|---|']
    for row in all_rows:
        raw=row['raw'].replace('\n',' ').replace('|','&#124;')
        table.append(f"| {row['packet_id']} | {row['condition']} | `{raw}` |")
    (out/'all_responses.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    quality=json.loads((ROOT/'runs/B11_eval_evaluation_20261204/summary.json').read_text())['groups']
    speed=json.loads((ROOT/'runs/B11_merge_evaluation_20261204/summary.json').read_text())['groups']
    speed=next(iter(speed.values()))
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    axes[0].plot([r['step'] for r in steps],[r['loss'] for r in steps])
    axes[0].set(xlabel='Optimizer step',ylabel='Assistant loss',title='Warm-start training')
    names=list(quality)
    for condition,offset in [('prior',-.18),('candidate',.18)]:
        axes[1].bar([j+offset for j in range(len(names))],
                    [100*quality[n][condition]['accuracy'] for n in names],
                    width=.36,label=condition)
    axes[1].set(xticks=list(range(len(names))),xticklabels=names,ylim=(0,105),
                ylabel='Entity exact accuracy (%)')
    axes[1].tick_params(axis='x',rotation=35,labelsize=7)
    axes[1].legend()
    axes[2].bar(['unmerged','merged'],
                [speed[c]['latency_s']['total'] for c in ['unmerged','merged']])
    axes[2].set(ylabel='Sum of 32 request times (seconds)',
                title='B10 fixed weight; merge separately')
    fig.suptitle('B11: language role quality and deployment timing; no robot success measured')
    fig.tight_layout()
    fig.savefig(out/'comparison.png',dpi=160)
    plt.close(fig)
    probe=json.loads((ROOT/'runs/B11_final_remote_probe_20261204.json').read_text())
    assert probe['exit']==0 and 'B11_PROCESSES []' in probe['output']
    remote_commands=[json.loads(line) for line in probe['output'].splitlines()
                     if line.startswith('{"argv":')]
    sessions=next(r for r in remote_commands if r['argv'][0]=='tmux')
    assert 'rua-B11_' not in sessions['stdout']
    gpu=next(r for r in remote_commands if r['argv'][0]=='nvidia-smi'
             and '--query-gpu=' in r['argv'][1])
    selected=[r.split(',') for r in gpu['stdout'].splitlines()
              if r.split(',')[1].strip().split(':')[1].lower()=='1a']
    assert len(selected)==1 and int(selected[0][2])<128
    paths=list((ROOT/'deployment/worker_b').glob('b11*.py'))
    for path in paths:
        ast.parse(path.read_text(encoding='utf-8'))
    links=0
    for path in [ROOT/'docs/research/B/report-20261204-package11.md',
                 ROOT/'deployment/worker_b/B11-README.md']:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' not in target and not target.startswith('#'):
                resolved=(path.parent/target).resolve()
                pending={out/'validation.json',out/'independent_crosscheck.json'}
                assert resolved in {p.resolve() for p in pending} or resolved.exists(),(path,target)
                links+=1
    checks=dict(source_ast=len(paths),document_links=links,inference_requests=634,
                training_steps=100,adapter_artifact_finite_keys_sha=True,
                eval_and_merge_body_identity_verified=True,merge_original_memory_restored=True,
                remote_resources_released=True)
    (out/'validation.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(dict(accounting=report,validation=checks),indent=2))


if __name__=='__main__':
    main()
