import hashlib
import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT=Path(__file__).resolve().parents[2]


def main():
    run=ROOT/'runs/B8_semantic_20261204_final'
    evaluation=ROOT/'runs/B8_semantic_evaluation_20261204'
    out=ROOT/'runs/B8_semantic_review_20261204'
    out.mkdir(exist_ok=False)
    rows=[json.loads(s) for s in (run/'predictions.jsonl').read_text().splitlines()]
    details=json.loads((evaluation/'strict_details.json').read_text())
    lookup={(d['packet_id'],d['variant']):d for d in details}
    warm={}
    table=['| Packet | Variant | Raw output | Semantic correct |',
           '|---|---|---|---|']
    for row in rows:
        raw=row['raw'].replace('\n',' ').replace('|','&#124;')
        correct=lookup[row['packet_id'],row['condition']]['semantic_correct']
        table.append(f"| {row['packet_id']} | {row['condition']} | `{raw}` | {correct} |")
    (out/'responses.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    for condition in ['full','compact']:
        selected=[r for r in rows if r['condition']==condition and r['warm']]
        warm[condition]={key:dict(n=len(selected),p50=float(np.percentile(
            [r[key] for r in selected],50)),p95=float(np.percentile(
            [r[key] for r in selected],95)))
            for key in ['latency_s','first_token_s','decode_after_first_s']}
    accounting={c:{k:sum(r['usage'][k] for r in rows if r['condition']==c)
                    for k in ['prompt_tokens','completion_tokens','total_tokens']}
                for c in ['full','compact']}
    report=dict(warm_after_first_pair=warm,usage=accounting,
                raw_sha256=hashlib.sha256((run/'predictions.jsonl').read_bytes()).hexdigest(),
                all_requests=len(rows),gpt_requests=0,robot_actions=0,
                scope='40 instrumented text requests; no GPT or control-loop comparison')
    (out/'review.json').write_text(json.dumps(report,indent=2))
    fig,axes=plt.subplots(1,3,figsize=(12,3.7))
    axes[0].bar(['full','compact'],[10,2],color=['#3975a9','#ba5252'])
    axes[0].set(ylim=(0,20),ylabel='Jointly correct / 20',title='Semantic quality')
    for i,c in enumerate(['full','compact']):
        times=[r['latency_s'] for r in rows if r['condition']==c]
        axes[1].scatter([i]*len(times),times,alpha=.5)
    axes[1].set(xticks=[0,1],xticklabels=['full','compact'],ylabel='Seconds',
                title='Node-local request wall time')
    axes[2].bar(['full','compact'],[accounting[c]['prompt_tokens']
                                  for c in ['full','compact']],label='input')
    axes[2].bar(['full','compact'],[584,172],bottom=[26592,26932],label='output')
    axes[2].set(ylabel='Tokens / 20 requests',title='Total token use')
    axes[2].legend()
    fig.suptitle('B8: current full and compact both fail deployment acceptance')
    fig.tight_layout()
    fig.savefig(out/'semantic_comparison.png',dpi=160)
    plt.close(fig)
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
