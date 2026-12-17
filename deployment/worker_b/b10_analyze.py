import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
ALIASES={'akita_black_bowl':'black_bowl','black_book':'book',
         'chefmate_8_frypan':'frying_pan','milk':'milk_carton'}
REGRESSION_ALIASES={'bowl':'akita_black_bowl','black_bowl':'akita_black_bowl',
                    'white_mug':'porcelain_mug','yellow_and_white_mug':'white_yellow_mug',
                    'white_and_yellow_mug':'white_yellow_mug',
                    'cream_cheese_box':'cream_cheese','book':'black_book'}


def extract(raw,aliases):
    value=json.loads(raw)
    if not isinstance(value,dict) or set(value)!={'targets'}:
        raise ValueError('Exact targets schema required')
    items=value['targets']
    if not isinstance(items,list) or any(not isinstance(t,str) or
        re.fullmatch('[a-z][a-z0-9_]*',t) is None for t in items):
        raise ValueError('Snake-case list required')
    normalized=[aliases.get(t,t) for t in items]
    if len(normalized)!=len(set(normalized)):
        raise ValueError('Duplicate targets')
    return normalized


def wilson(correct,total):
    z=1.959963984540054
    p=correct/total
    scale=1+z*z/total
    center=(p+z*z/(2*total))/scale
    radius=z*((p*(1-p)/total+z*z/(4*total*total))**.5)/scale
    return [center-radius,center+radius]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--validation',action='store_true')
    args=parser.parse_args()
    rows=[json.loads(s) for s in (args.run/'predictions.jsonl').read_text().splitlines()]
    if args.validation:
        sources=[('validation',ROOT/'runs/A_entity_20261204_package10_data_v2/'
                  'validation_scoring.json',{})]
    else:
        sources=[('test',ROOT/'runs/A_entity_20261204_package10_data_v2/test_scoring.json',{}),
                 ('benchmark',ROOT/'runs/A_entity_20261204_package10_bench/scoring.json',ALIASES),
                 ('regression',ROOT/'runs/A_entity_20261204_package10_regression/scoring.json',
                  REGRESSION_ALIASES)]
    details=[]
    summaries={}
    for split,path,aliases in sources:
        labels=json.loads(path.read_text())
        ids={r['packet_id'] for r in labels}
        summaries[split]={}
        for condition in sorted({r['condition'] for r in rows}):
            selected=[r for r in rows if r['packet_id'] in ids and r['condition']==condition]
            lookup={r['packet_id']:r for r in selected}
            assert len(lookup)==len(selected)
            counts=Counter()
            for label in labels:
                row=lookup.get(label['packet_id'])
                result=dict(packet_id=label['packet_id'],split=split,condition=condition,
                            valid=False,correct=False,strict_correct=False,
                            group=label.get('family',label.get('template_id','unknown')),
                            error_type='missing' if row is None else 'format')
                try:
                    targets=extract(row['raw'],aliases)
                    expected={aliases.get(t,t) for t in label['targets']}
                    strict=extract(row['raw'],{})
                    missing=sorted(expected-set(targets))
                    extra=sorted(set(targets)-expected)
                    result.update(valid=True,correct=not missing and not extra,
                                  strict_correct=set(strict)==set(label['targets']),
                                  missing_targets=missing,extra_targets=extra,
                                  error_type='correct' if not missing and not extra else
                                  'mixed' if missing and extra else
                                  'omission' if missing else 'extra')
                except (ValueError,TypeError,KeyError):
                    pass
                counts.update({k:int(result[k]) for k in ['valid','correct','strict_correct']})
                counts['missing']+=row is None
                details.append(result)
            times=[r['latency_s'] for r in selected if r.get('latency_s') is not None]
            summaries[split][condition]=dict(
                counts,total=len(labels),accuracy=counts['correct']/len(labels),
                wilson95=wilson(counts['correct'],len(labels)),
                per_group={g:dict(correct=sum(d['correct'] for d in details if
                                             d['split']==split and d['condition']==condition
                                             and d['group']==g),
                                  total=sum(d['split']==split and d['condition']==condition
                                            and d['group']==g for d in details))
                           for g in {d['group'] for d in details if d['split']==split and
                                     d['condition']==condition}},
                latency_s=dict(n=len(times),p50=float(np.median(times)) if times else None,
                               p95=float(np.percentile(times,95)) if times else None,
                               sum=sum(times)),
                usage={k:sum((r.get('usage') or {}).get(k,0) for r in selected) for k in [
                    'prompt_tokens','completion_tokens','total_tokens']},
                usage_missing=sum(r.get('usage') is None for r in selected),
                errors=sum(bool(r.get('error')) for r in selected),
                output_limits=sum(r.get('output_limit_hit',False) for r in selected),
                non_eos=sum(bool(r.get('generated_ids')) and r['generated_ids'][-1]
                            not in [248046,248044] for r in selected))
    args.out.mkdir(exist_ok=False)
    paired={}
    for split in summaries:
        group=[d for d in details if d['split']==split]
        by_key={(d['packet_id'],d['condition']):d for d in group}
        counter=Counter()
        for packet in {d['packet_id'] for d in group}:
            if (packet,'adapter') in by_key:
                key=f"baseline_{by_key[packet,'baseline']['correct']}_adapter_{by_key[packet,'adapter']['correct']}"
                counter[key]+=1
        paired[split]=dict(counter)
    report=dict(summary=summaries,paired=paired,model_requests=len(rows),
                raw_sha256=hashlib.sha256((args.run/'predictions.jsonl').read_bytes()).hexdigest(),
                robot_actions=0,task_success_measured=False)
    (args.out/'summary.json').write_text(json.dumps(report,indent=2))
    (args.out/'details.json').write_text(json.dumps(details,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
