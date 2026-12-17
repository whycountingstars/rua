import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    source=ROOT/'runs/A_entity_20261204_package10_data_v2'
    plan=json.loads((source/'plan.json').read_text())
    records={split:[json.loads(s) for s in (source/(split+'.jsonl')).read_text().splitlines()]
             for split in ['train','validation']}
    inputs={}
    targets={}
    templates={}
    for split,rows in records.items():
        assert len(rows)==plan['counts'][split]
        assert hashlib.sha256((source/(split+'.jsonl')).read_bytes()).hexdigest()==(
            plan['files'][split+'.jsonl'])
        inputs[split]=set()
        targets[split]=set()
        templates[split]=set()
        for row in rows:
            assert [m['role'] for m in row['messages']]==['system','user','assistant']
            assert row['messages'][1]['content']==row['instruction']
            assert json.loads(row['messages'][2]['content'])==dict(targets=row['targets'])
            assert hashlib.sha256(row['messages'][0]['content'].encode()).hexdigest()==(
                plan['model_system_sha256'])
            assert row['instruction'] not in inputs[split]
            inputs[split].add(row['instruction'])
            targets[split].update(row['targets'])
            templates[split].add(row['template_id'])
    assert not inputs['train']&inputs['validation']
    assert not targets['train']&targets['validation']
    assert not templates['train']&templates['validation']
    bundle=ROOT/'runs/B10_training_bundle_20261204'
    assert {p.name for p in bundle.iterdir()}=={'plan.json','train.jsonl','validation.jsonl'}
    eval_plan=json.loads((ROOT/'runs/B10_frozen_eval_20261204/evaluation_plan.json').read_text())
    assert len(eval_plan['jobs'])==133
    assert len({j['packet_id'] for j in eval_plan['jobs']})==133
    assert all(set(m)=={'role','content'} and m['role'] in ['system','user']
               for j in eval_plan['jobs'] for m in j['body']['messages'])
    assert all(j['body']['max_tokens']==96 for j in eval_plan['jobs'])
    report=dict(counts={s:len(r) for s,r in records.items()},prompt_answer_isolated=True,
                input_target_template_disjoint=True,train_bundle_has_no_tests_or_scoring=True,
                frozen_eval_inputs=133,test_labels_not_read=True)
    out=ROOT/'runs/B10_data_audit_20261204.json'
    assert not out.exists()
    out.write_text(json.dumps(report,indent=2))
    print(json.dumps(report))


if __name__=='__main__':
    main()
