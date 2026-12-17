import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from b10_analyze import ALIASES, REGRESSION_ALIASES, extract, wilson

ROOT=Path(__file__).resolve().parents[2]
PROFILES={'strict':{},'benchmark':ALIASES,'regression':REGRESSION_ALIASES}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--scope',choices=['validation','evaluation','merge'],required=True)
    args=parser.parse_args()
    rows=[json.loads(s) for s in (args.run/'predictions.jsonl').read_text().splitlines()]
    if args.scope=='validation':
        labels=json.loads((ROOT/'runs/A_entity_20261204_package11_data_v3/'
                           'validation_scoring.json').read_text())
    elif args.scope=='merge':
        labels=json.loads((ROOT/'runs/A_entity_20261204_package10_regression/scoring.json')
                          .read_text())
        labels=[dict(r,evaluation_group='merge_historical32',score_profile='regression')
                for r in labels]
    else:
        labels=json.loads((ROOT/'runs/A_entity_20261204_package11_eval/scoring.json').read_text())
    conditions=['unmerged','merged'] if args.scope=='merge' else ['prior','candidate']
    keys={(r['packet_id'],r['condition']) for r in rows}
    assert len(keys)==len(rows)
    assert keys=={(r['packet_id'],c) for r in labels for c in conditions}
    assert all(r['generated_ids']==r['streamed_ids'] for r in rows)
    groups={}
    details=[]
    lookup={(r['packet_id'],r['condition']):r for r in rows}
    for group in sorted({r.get('evaluation_group','validation') for r in labels}):
        selected=[r for r in labels if r.get('evaluation_group','validation')==group]
        profiles={r.get('score_profile','strict') for r in selected}
        assert len(profiles)==1
        aliases=PROFILES[profiles.pop()]
        groups[group]={}
        for condition in conditions:
            subset=[]
            for label in selected:
                row=lookup[label['packet_id'],condition]
                item=dict(packet_id=label['packet_id'],condition=condition,group=group,
                          valid=False,correct=False,strict_correct=False,
                          family=label.get('family',label.get('template_id','unknown')))
                try:
                    got=extract(row['raw'],aliases)
                    expected={aliases.get(t,t) for t in label['targets']}
                    item.update(valid=True,correct=set(got)==expected,
                                strict_correct=set(extract(row['raw'],{}))==set(label['targets']),
                                missing=sorted(expected-set(got)),extra=sorted(set(got)-expected))
                except (ValueError,TypeError,KeyError):
                    pass
                subset.append(item)
                details.append(item)
            records=[lookup[r['packet_id'],condition] for r in selected]
            times=[r['latency_s'] for r in records]
            switches=[r.get('adapter_restore_s',r.get('weight_switch_s',0)) for r in records]
            correct=sum(d['correct'] for d in subset)
            groups[group][condition]=dict(correct=correct,valid=sum(d['valid'] for d in subset),
                strict_correct=sum(d['strict_correct'] for d in subset),total=len(selected),
                accuracy=correct/len(selected),wilson95=wilson(correct,len(selected)),
                latency_s=dict(p50=float(np.median(times)),p95=float(np.percentile(times,95)),
                               total=sum(times)),switch_s=sum(switches),
                usage={k:sum((r.get('usage') or {}).get(k,0) for r in records) for k in [
                    'prompt_tokens','completion_tokens','total_tokens']},
                usage_missing=sum(not r.get('usage') for r in records),
                errors=sum(bool(r.get('error')) for r in records),
                output_limits=sum(r['output_limit_hit'] for r in records),
                non_eos=sum(r['generated_ids'][-1] not in [248046,248044] for r in records))
    paired={}
    for group in groups:
        keyed={(d['packet_id'],d['condition']):d for d in details if d['group']==group}
        pairs=[(keyed[k,conditions[0]]['correct'],keyed[k,conditions[1]]['correct'])
               for k,c in keyed if c==conditions[0]]
        paired[group]=dict(gains=sum(not a and b for a,b in pairs),
                           losses=sum(a and not b for a,b in pairs),
                           both_correct=sum(a and b for a,b in pairs),
                           both_wrong=sum(not a and not b for a,b in pairs))
    report=dict(groups=groups,paired=paired,model_requests=len(rows),
                raw_sha256=hashlib.sha256((args.run/'predictions.jsonl').read_bytes()).hexdigest(),
                robot_actions=0,pure_prefill_measured=False,conditions=conditions)
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(report,indent=2))
    (args.out/'details.json').write_text(json.dumps(details,indent=2))
    print(json.dumps({g:{c:r['correct'] for c,r in v.items()} for g,v in groups.items()}))


if __name__=='__main__':
    main()
