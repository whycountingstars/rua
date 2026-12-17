import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from b8_protocol import parse_compact, parse_full

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
from semantic_score import score  # noqa: E402


def stats(values):
    return dict(p50=float(np.percentile(values,50)),p95=float(np.percentile(values,95)),
                sum=float(sum(values))) if values else None


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    complete=json.loads((args.run/'complete.json').read_text())
    assert complete['all_requests_complete'] and complete['requests']==complete['expected']==40
    rows=[json.loads(s) for s in (args.run/'predictions.jsonl').read_text().splitlines()]
    plan=json.loads((ROOT/'runs/B8_semantic_plan_20261204/plan.json').read_text())
    assert hashlib.sha256(Path(plan['source']).read_bytes()).hexdigest()==plan['source_sha256']
    expected_pairs={(p,c) for p in plan['packet_ids'] for c in ['full','compact']}
    assert len(rows)==40 and {(r['packet_id'],r['condition']) for r in rows}==expected_pairs
    normalized=[]
    for row in rows:
        assert row['streamed_ids']==row['generated_ids']
        try:
            parsed=(parse_full if row['condition']=='full' else parse_compact)(row['raw'])
        except (ValueError,TypeError,KeyError):
            parsed=None
        normalized.append(dict(packet_id=row['packet_id'],variant=row['condition'],prediction=parsed,
                               model_total_s=row.get('latency_s'),
                               input_tokens=(row.get('usage') or {}).get('prompt_tokens'),
                               output_tokens=(row.get('usage') or {}).get('completion_tokens')))
    labels=json.loads((ROOT/'runs/A_benchmark_20261204_packets_v1/scoring_semantics.json').read_text())
    strict=score(labels,normalized)
    alias_rows=json.loads(json.dumps(normalized))
    alias_labels=json.loads(json.dumps(labels))
    for row in alias_rows:
        if row['prediction']:
            row['prediction']['targets']=['book' if t=='black_book' else t
                                          for t in row['prediction']['targets']]
    for row in alias_labels:
        row['targets']=['book' if t=='black_book' else t for t in row['targets']]
    alias=score(alias_labels,alias_rows)
    timing={}
    for condition in ['full','compact']:
        selected=[r for r in rows if r['condition']==condition]
        timing[condition]={key:stats([r[key] for r in selected if r.get(key) is not None])
                           for key in ['latency_s','preprocess_s','transfer_s','first_token_s',
                                       'decode_after_first_s','generate_s']}
    strict_lookup={(d['packet_id'],d['variant']):d for d in strict['details']}
    alias_lookup={(d['packet_id'],d['variant']):d for d in alias['details']}
    transitions={}
    for label,result in [('strict',strict_lookup),('book_alias',alias_lookup)]:
        counts={}
        for packet in plan['packet_ids']:
            key=f"full_{result[packet,'full']['semantic_correct']}_compact_{result[packet,'compact']['semantic_correct']}"
            counts[key]=counts.get(key,0)+1
        transitions[label]=counts
    report=dict(
        strict_original_labels=strict['variants'],book_alias_normalized=alias['variants'],
        timing=timing,paired_transitions=transitions,
        total_wall_ratio=timing['compact']['latency_s']['sum']/timing['full']['latency_s']['sum'],
        known_requests=len(rows),usage_missing=sum(r.get('usage') is None for r in rows),
        usage={key:sum((r.get('usage') or {}).get(key,0) for r in rows)
               for key in ['prompt_tokens','completion_tokens','total_tokens']},
        errors=sum('error' in r for r in rows),
        output_limits=sum(r['output_limit_hit'] for r in rows),
        native_task_success_measured=False,gpt_baseline_measured=False,
        pure_prefill_isolated=False,
        limitations=['Synchronized TTFT includes prefill and first decode',
                     'Text detections/instruction routing; no pixel localization or robot success',
                     'Streamer synchronization overhead; 20 related observations'],
    )
    args.out.mkdir(exist_ok=False)
    for name,value in [('summary',report),('strict_details',strict['details']),
                       ('book_alias_details',alias['details']),('normalized_predictions',normalized)]:
        (args.out/(name+'.json')).write_text(json.dumps(value,indent=2))
    (args.out/'predictions_for_A.jsonl').write_text(
        ''.join(json.dumps(r)+'\n' for r in normalized))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
