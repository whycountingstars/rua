import ast
import hashlib
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
RUNS={
    'original_dev':('B9_semantic_original_20261204_r1','development_plan.json'),
    'original_screen':('B9_screen_original_20261204_r1','screen_plan.json'),
    'fla_cold_dev':('B9_semantic_fla_20261204_r1','development_plan.json'),
    'coder_entities':('B9_entities_coder_20261204_r1','entities_plan.json'),
    'base_entities':('B9_entities_base_20261204_r1','entities_plan.json'),
    'fla_cached_dev':('B9_semantic_fla_cached_20261204_r2','development_plan.json'),
}


def main():
    out=ROOT/'runs/B9_final_review_20261204'
    out.mkdir(exist_ok=False)
    accounting={}
    tables=['| Job | Packet | Condition | Raw response |',
            '|---|---|---|---|']
    for name,(folder,plan_name) in RUNS.items():
        run=ROOT/'runs'/folder
        complete=json.loads((run/'complete.json').read_text())
        assert complete['all_requests_complete'] and complete['errors']==0
        plan_path=ROOT/'runs/B9_frozen_plans_20261204'/plan_name
        plan=json.loads(plan_path.read_text())
        load=json.loads((run/'load.json').read_text())
        assert load['plan_sha256']==hashlib.sha256(plan_path.read_bytes()).hexdigest()
        raw=(run/'predictions.jsonl').read_bytes()
        rows=[json.loads(s) for s in raw.splitlines()]
        assert len(rows)==len(plan['jobs'])==complete['requests']
        lookup={(r['packet_id'],r['condition']):r for r in rows}
        assert len(lookup)==len(rows)
        for job in plan['jobs']:
            row=lookup[job['packet_id'],job['condition']]
            digest=hashlib.sha256(json.dumps(job['body'],sort_keys=True,
                                            ensure_ascii=False).encode()).hexdigest()
            assert digest==row['body_sha256']
            assert row['generated_ids']==row['streamed_ids']
            assert row['usage']['total_tokens']==sum(row['usage'][k] for k in [
                'prompt_tokens','completion_tokens'])
            text=row['raw'].replace('\n',' ').replace('|','&#124;')
            tables.append(f"| {name} | {row['packet_id']} | {row['condition']} | `{text}` |")
        accounting[name]=dict(requests=len(rows),plan_sha256=load['plan_sha256'],
                              predictions_sha256=hashlib.sha256(raw).hexdigest(),
                              load_s=load['load_s'],model=load.get('model','coder'),
                              backend=load['backend'],
                              request_wall_s=sum(r['latency_s'] for r in rows),
                              usage_missing=sum(r.get('usage') is None for r in rows),
                              output_limit_hits=sum(r['output_limit_hit'] for r in rows),
                              non_eos=sum(r['generated_ids'][-1] not in [248046,248044]
                                          for r in rows),
                              peak_allocated_mib=max(r['peak_allocated_mib'] for r in rows),
                              usage={k:sum(r['usage'][k] for r in rows) for k in [
                                  'prompt_tokens','completion_tokens','total_tokens']})
    total=dict(requests=sum(a['requests'] for a in accounting.values()),
               usage={k:sum(a['usage'][k] for a in accounting.values()) for k in [
                   'prompt_tokens','completion_tokens','total_tokens']},
               load_s=sum(a['load_s'] for a in accounting.values()),
               request_wall_s=sum(a['request_wall_s'] for a in accounting.values()),
               usage_missing=sum(a['usage_missing'] for a in accounting.values()),
               non_eos=sum(a['non_eos'] for a in accounting.values()),
               robot_actions=0,gpt_requests=0,training=False,
               excludes='Setup/download/SSH/agent time not included in model wall sum')
    assert total['requests']==268 and total['non_eos']==1
    (out/'accounting.json').write_text(json.dumps(dict(jobs=accounting,total=total),indent=2))
    (out/'all_responses.md').write_text('\n'.join(tables)+'\n',encoding='utf-8')
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    axes[0].bar(['orig','policy','compact'],[10,10,9],color='#3f78a2')
    axes[0].set(ylim=(0,20),ylabel='Jointly correct / 20',title='Route+targets development')
    axes[1].bar(['route full','route compact','entities C','entities B'],[3,3,10,10],
                color=['#3f78a2','#3f78a2','#b47c36','#b47c36'])
    axes[1].set(ylim=(0,12),ylabel='Jointly correct / 12',title='Screening: changed roles')
    axes[1].tick_params(axis='x',rotation=20)
    labels=['original_dev','fla_cold_dev','fla_cached_dev']
    axes[2].bar(['original','FLA cold','FLA cached'],
                [accounting[k]['request_wall_s'] for k in labels])
    axes[2].set(ylabel='Sum request wall / 60 (seconds)',title='Full cost includes cold JIT')
    fig.suptitle('B9: no candidate approved for robot actions')
    fig.tight_layout()
    fig.savefig(out/'comparison.png',dpi=160)
    plt.close(fig)
    paths=list((ROOT/'deployment/worker_b').glob('b9*.py'))
    for path in paths:
        ast.parse(path.read_text(encoding='utf-8'))
    links=0
    for path in [ROOT/'docs/research/B/report-20261204-package9.md',
                 ROOT/'deployment/worker_b/B9-README.md']:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' not in target and not target.startswith('#'):
                assert (path.parent/target).resolve().exists(),(path,target)
                links+=1
    probe=json.loads((ROOT/'runs/B9_final_remote_probe_20261204.json').read_text())
    assert probe['exit']==0 and 'B9_PROCESSES []' in probe['output']
    assert 'no server running' in probe['output']
    checks=dict(source_ast=len(paths),document_links=links,requests=268,plan_body_sha=True,
                usage_and_generated_ids=True,remote_idle=True,
                output_limits=sum(a['output_limit_hits'] for a in accounting.values()),
                total_tokens=total['usage']['total_tokens'])
    from semantic_score import score

    reviews={
        'original_dev':'B9_semantic_original_evaluation_20261204',
        'original_screen':'B9_screen_original_evaluation_20261204',
        'fla_cold_dev':'B9_semantic_fla_cold_evaluation_20261204',
        'fla_cached_dev':'B9_semantic_fla_cached_evaluation_20261204',
    }
    checks['final_scorer_rechecks']=0
    for name,folder in reviews.items():
        review=ROOT/'runs'/folder
        normalized=[json.loads(s) for s in (review/'predictions_for_A.jsonl')
                    .read_text().splitlines()]
        label_path=ROOT/'runs'/('A_benchmark_20261204_package9_packets' if
                               name=='original_screen' else 'A_benchmark_20261204_packets_v1')
        final=score(json.loads((label_path/'scoring_semantics.json').read_text()),normalized)
        previous=json.loads((review/'summary.json').read_text())['variants']
        for condition,value in final['variants'].items():
            assert all(value[k]==previous[condition][k] for k in [
                'valid','route_correct','targets_correct','semantic_correct'])
        checks['final_scorer_rechecks']+=1
    (out/'validation.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(dict(total=total,validation=checks),indent=2))


if __name__=='__main__':
    main()
