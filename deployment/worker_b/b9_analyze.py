import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from b8_protocol import parse_full

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
from semantic_score import score  # noqa: E402


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--labels',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    rows=[json.loads(s) for s in (args.run/'predictions.jsonl').read_text().splitlines()]
    plan=json.loads(args.plan.read_text())
    pairs={(j['packet_id'],j['condition']) for j in plan['jobs']}
    assert len(rows)==len(pairs) and {(r['packet_id'],r['condition']) for r in rows}==pairs
    assert all(not r.get('error') for r in rows)
    assert all(r['generated_ids']==r['streamed_ids'] for r in rows if r['instrumented'])
    normalized=[]
    for row in rows:
        try:
            value=parse_full(row['raw'])
        except (ValueError,TypeError,KeyError):
            value=None
        normalized.append(dict(packet_id=row['packet_id'],variant=row['condition'],
                               prediction=value,model_total_s=row.get('latency_s'),
                               input_tokens=(row.get('usage') or {}).get('prompt_tokens'),
                               output_tokens=(row.get('usage') or {}).get('completion_tokens')))
    labels=json.loads(args.labels.read_text())
    scored=score(labels,normalized)
    timing={}
    for condition in plan['conditions']:
        selected=[r for r in rows if r['condition']==condition]
        timing[condition]={}
        for warm in [False,True]:
            group=[r for r in selected if not warm or r['warm']]
            timing[condition]['warm' if warm else 'all']={}
            for key in ['latency_s','preprocess_s','transfer_s','first_token_s',
                        'request_to_first_token_s','decode_after_first_s','generate_s']:
                values=[r[key] for r in group if r.get(key) is not None]
                timing[condition]['warm' if warm else 'all'][key]=dict(
                    n=len(values),p50=float(np.percentile(values,50)),
                    p95=float(np.percentile(values,95)),sum=float(sum(values))) if values else None
    report=dict(variants=scored['variants'],timing=timing,
                known_requests=len(rows),usage_missing=sum(r.get('usage') is None for r in rows),
                output_limit_hits=sum(r['output_limit_hit'] for r in rows),
                non_eos_endings=[dict(packet_id=r['packet_id'],condition=r['condition'],
                                     generated_tokens=len(r['generated_ids']),
                                     last_token=r['generated_ids'][-1],latency_s=r['latency_s'])
                                 for r in rows if r['generated_ids'] and
                                 r['generated_ids'][-1] not in [248046,248044]],
                usage={k:sum((r.get('usage') or {}).get(k,0) for r in rows)
                       for k in ['prompt_tokens','completion_tokens','total_tokens']},
                load=json.loads((args.run/'load.json').read_text()),
                raw_sha256=hashlib.sha256((args.run/'predictions.jsonl').read_bytes()).hexdigest(),
                scorer_sha256=hashlib.sha256((ROOT/'deployment/benchmarks/semantic_score.py')
                                            .read_bytes()).hexdigest(),
                native_success_measured=False,pure_prefill_measured=False)
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(report,indent=2))
    (args.out/'details.json').write_text(json.dumps(scored['details'],indent=2))
    (args.out/'predictions_for_A.jsonl').write_text(
        ''.join(json.dumps(r)+'\n' for r in normalized))
    print(json.dumps(dict(variants=report['variants'],usage=report['usage']),indent=2))


if __name__=='__main__':
    main()
