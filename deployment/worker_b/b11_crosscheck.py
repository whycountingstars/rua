import hashlib
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
from package11_score import score, validate_inputs  # noqa: E402


def main():
    out=ROOT/'runs/B11_final_review_20261204'
    train=ROOT/'runs/B11_train_20261204_r1'
    complete=json.loads((train/'complete.json').read_text())
    prior='e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5'
    cases=[('validation',train,ROOT/'runs/A_entity_20261204_package11_data_v3/validation_plan.json',
            ROOT/'runs/A_entity_20261204_package11_data_v3/validation_scoring.json',
            'B11_validation_evaluation_20261204',['prior','candidate']),
           ('evaluation',ROOT/'runs/B11_eval_20261204_r1',
            ROOT/'runs/B11_frozen_plans_20261204/evaluation_plan.json',
            ROOT/'runs/A_entity_20261204_package11_eval/scoring.json',
            'B11_eval_evaluation_20261204',['prior','candidate']),
           ('merge',ROOT/'runs/B11_merge_20261204_r1',
            ROOT/'runs/B11_frozen_plans_20261204/merge_plan.json',
            ROOT/'runs/A_entity_20261204_package10_regression/scoring.json',
            'B11_merge_evaluation_20261204',['unmerged','merged'])]
    checked=0
    response_checks=0
    receipts={}
    for name,run,plan_path,label_path,folder,conditions in cases:
        rows=[json.loads(s) for s in (run/'predictions.jsonl').read_text().splitlines()]
        plan=json.loads(plan_path.read_text())
        labels=json.loads(label_path.read_text())
        if name=='merge':
            labels=[dict(r,evaluation_group='merge_historical32',score_profile='regression')
                    for r in labels]
        identities={conditions[0]:prior,conditions[1]:prior if name=='merge'
                    else complete['adapter_sha256']}
        validate_inputs(plan,rows,conditions,identities)
        result=score(labels,rows,conditions)
        ours=json.loads((ROOT/'runs'/folder/'summary.json').read_text())['groups']
        our_details={(r['packet_id'],r['condition']):r for r in json.loads(
            (ROOT/'runs'/folder/'details.json').read_text())}
        if name=='merge':
            result={next(iter(ours)):next(iter(result.values()))}
        for group,value in result.items():
            for detail in value['details']:
                other=our_details[detail['packet_id'],detail['condition']]
                assert all(detail[k]==other[k] for k in ['valid','correct'])
                response_checks+=1
            for condition,item in value['scores'].items():
                assert all(item[k]==ours[group][condition][k] for k in ['valid','correct','total'])
                assert item['total_tokens']==ours[group][condition]['usage']['total_tokens']
                assert item['strict_literal_correct']==ours[group][condition]['strict_correct']
                checked+=1
        receipts[name]=dict(plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),
                            label_sha256=hashlib.sha256(label_path.read_bytes()).hexdigest())
    probe=json.loads((ROOT/'runs/B11_final_remote_probe_20261204.json').read_text())
    text=next(s for s in probe['output'].splitlines() if s.startswith('SOURCE_CONTROLS_SHA '))
    remote=json.loads(text.removeprefix('SOURCE_CONTROLS_SHA '))
    snap=json.loads((ROOT/'runs/B11_source_snapshot_20261204/manifest.json').read_text())
    assert all(remote['/home/wangxiaoyu/rua/worker_b11/'+n]==d for n,d in snap.items())
    links=0
    destination=out/'independent_crosscheck.json'
    for path in [ROOT/'docs/research/B/report-20261204-package11.md',
                 ROOT/'deployment/worker_b/B11-README.md']:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' not in target:
                resolved=(path.parent/target).resolve()
                assert resolved==destination.resolve() or resolved.exists(),(path,target)
                links+=1
    result=dict(scorer_conditions_verified=checked,source_sha_verified=True,
                response_scores_verified=response_checks,
                frozen_receipts=receipts,document_links=links)
    destination.write_text(json.dumps(result,indent=2))
    path=out/'validation.json'
    checks=json.loads(path.read_text())
    checks.update(document_links=links,independent_scorer_conditions=checked,source_sha_verified=True)
    path.write_text(json.dumps(checks,indent=2))
    print(json.dumps(result))


if __name__=='__main__':
    main()
