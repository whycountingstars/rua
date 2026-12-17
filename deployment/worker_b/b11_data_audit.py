import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    source=ROOT/'runs/A_entity_20261204_package11_data_v3'
    plan=json.loads((source/'plan.json').read_text())
    train=[json.loads(s) for s in (source/'train.jsonl').read_text().splitlines()]
    validation=[json.loads(s) for s in (source/'validation.jsonl').read_text().splitlines()]
    old=[json.loads(s) for s in (ROOT/'runs/A_entity_20261204_package10_data_v2/train.jsonl')
         .read_text().splitlines()]
    old_inputs={r['instruction'] for r in old}
    assert len(train)==400 and len(validation)==32
    assert len({r['sample_id'] for r in train})==400
    assert len({r['instruction'] for r in train})==400
    assert sum(r['instruction'] in old_inputs for r in train)==200
    for name in ['train.jsonl','validation.jsonl']:
        assert hashlib.sha256((source/name).read_bytes()).hexdigest()==plan['files'][name]
        copied=ROOT/'runs/B11_training_bundle_20261204'/name
        assert copied.read_bytes()==(source/name).read_bytes()
    for row in train+validation:
        assert [m['role'] for m in row['messages']]==['system','user','assistant']
        assert row['messages'][1]['content']==row['instruction']
        assert json.loads(row['messages'][2]['content'])==dict(targets=row['targets'])
    assert not {r['instruction'] for r in train}&{r['instruction'] for r in validation}
    assert {p.name for p in (ROOT/'runs/B11_training_bundle_20261204').iterdir()}=={
        'train.jsonl','validation.jsonl','plan.json'}
    evaluation=json.loads((ROOT/'runs/B11_frozen_plans_20261204/evaluation_plan.json').read_text())
    assert len(evaluation['jobs'])==253
    assert len({j['packet_id'] for j in evaluation['jobs']})==253
    assert all(j['body']['max_tokens']==96 for j in evaluation['jobs'])
    assert all(m['role'] in ['system','user'] for j in evaluation['jobs']
               for m in j['body']['messages'])
    merge=json.loads((ROOT/'runs/B11_frozen_plans_20261204/merge_plan.json').read_text())
    assert len(merge['jobs'])==32
    report=dict(train=400,old_replay=200,new_roles=200,validation=32,eval_inputs=253,
                merge_inputs=32,sha_verified=True,trainer_excludes_test_and_scoring=True,
                assistant_labels_excluded_from_model_prompt=True,
                prior_sha256=plan['prior_adapter_sha256'])
    out=ROOT/'runs/B11_data_audit_20261204.json'
    assert not out.exists()
    out.write_text(json.dumps(report,indent=2))
    print(json.dumps(report))


if __name__=='__main__':
    main()
