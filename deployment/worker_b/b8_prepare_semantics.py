import copy
import hashlib
import json
from pathlib import Path

from b8_protocol import compact_system

ROOT=Path(__file__).resolve().parents[2]


def main():
    source=ROOT/'runs/A_benchmark_20261204_packets_v1/model_inputs/text_requests.jsonl'
    rows=[json.loads(s) for s in source.read_text(encoding='utf-8').splitlines()]
    assert len(rows)==20 and len({r['packet_id'] for r in rows})==20
    jobs=[]
    for index,row in enumerate(rows):
        for condition in (['full','compact'] if index%2==0 else ['compact','full']):
            messages=copy.deepcopy(row['messages'])
            if condition=='compact':
                messages[0]['content']=compact_system(messages[0]['content'])
            jobs.append(dict(packet_id=row['packet_id'],condition=condition,
                             body=dict(messages=messages,
                                       max_tokens=192 if condition=='full' else 96)))
    out=ROOT/'runs/B8_semantic_plan_20261204'
    out.mkdir(exist_ok=False)
    plan=dict(schema='rua.B8.semantic.v1',source=str(source),
              source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              packet_ids=[r['packet_id'] for r in rows],trials=40,
              temperature=0,conditions=['full192','compact96'],
              model='existing Coder4B',counterbalanced_order=True,
              changes_only_output_contract=True,
              semantic_contract='Six routes, category targets list; no pixel/identity/state claims',
              scope='Frozen 20 initial observations; not robot task success',
              timing='processor/transfer/first generated token/decode/model node-local wall',
              limitations=['Known closed development instructions; no new benchmark success',
                           'Text contains detector predictions; no labels or object inventory',
                           'TTFT includes prefill/first-token work, not isolated prefill'],
              jobs=jobs)
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    print(json.dumps(dict(packets=len(rows),trials=len(jobs),plan=str(out))))


if __name__=='__main__':
    main()
