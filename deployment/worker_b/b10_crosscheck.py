import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
from package10_score import BENCH_ALIASES, ENTITY_ALIASES, evaluate  # noqa: E402


def main():
    out=ROOT/'runs/B10_final_review_20261204'
    result_path=out/'independent_crosscheck.json'
    receipt=json.loads((ROOT/'runs/B10_scoring_receipt_20261204.json').read_text())
    reports={key:json.loads((ROOT/'runs'/folder/'summary.json').read_text())['summary']
             for key,folder in [('validation','B10_validation_evaluation_20261204'),
                                ('evaluation','B10_eval_evaluation_20261204')]}
    count=0
    for split,item in receipt.items():
        path=ROOT/item['source']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256']
        run='B10_train_20261204_r1' if split=='validation' else 'B10_eval_20261204_r1'
        raw=[json.loads(s) for s in (ROOT/'runs'/run/'predictions.jsonl').read_text().splitlines()]
        labels=json.loads(path.read_text())
        ids={r['packet_id'] for r in labels}
        rows=[r for r in raw if r['packet_id'] in ids]
        aliases=BENCH_ALIASES if split=='benchmark' else (
            ENTITY_ALIASES if split=='regression' else {})
        scored=evaluate(labels,rows,aliases,['baseline','adapter'])
        ours=reports['validation' if split=='validation' else 'evaluation'][split]
        for condition,result in scored['summary'].items():
            assert all(result[k]==ours[condition][k] for k in ['valid','correct','total'])
            assert result['total_tokens']==ours[condition]['usage']['total_tokens']
            count+=1
    probe=json.loads((ROOT/'runs/B10_final_remote_probe_20261204.json').read_text())
    line=next(s for s in probe['output'].splitlines() if s.startswith('SOURCE_CONTROLS_SHA '))
    remote=json.loads(line.removeprefix('SOURCE_CONTROLS_SHA '))
    manifest=json.loads((ROOT/'runs/B10_eval_source_snapshot_20261204/manifest.json').read_text())
    assert all(remote['/home/wangxiaoyu/rua/worker_b10/'+n]==d for n,d in manifest.items())
    sources=list((ROOT/'deployment/worker_b').glob('b10*.py'))
    for path in sources:
        ast.parse(path.read_text(encoding='utf-8'))
    links=0
    for path in [ROOT/'docs/research/B/report-20261204-package10.md',
                 ROOT/'deployment/worker_b/B10-README.md']:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' not in target:
                resolved=(path.parent/target).resolve()
                assert resolved==result_path.resolve() or resolved.exists(),(path,target)
                links+=1
    checks=dict(independent_A_scorer_conditions=count,frozen_scoring_sha_unchanged=True,
                deployed_source_sha_matches_snapshot=True,source_ast=len(sources),
                document_links=links)
    result_path.write_text(json.dumps(checks,indent=2))
    path=out/'validation.json'
    previous=json.loads(path.read_text())
    previous.update(source_ast=len(sources),document_links=links,
                    independent_scorer_conditions=count,source_sha_verified=True)
    path.write_text(json.dumps(previous,indent=2))
    print(json.dumps(checks))


if __name__=='__main__':
    main()
