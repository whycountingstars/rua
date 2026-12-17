import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/benchmarks'))
from entity_plan import ENTITY_ALIASES, agent_route, parse_entities  # noqa: E402


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    labels=json.loads((ROOT/'runs/A_semantic_20261204_package9_entities_plan/scoring.json')
                      .read_text())
    rows=[json.loads(s) for s in (args.run/'predictions.jsonl').read_text().splitlines()]
    assert len(rows)==32 and len({r['packet_id'] for r in rows})==32
    lookup={r['packet_id']:r for r in rows}
    details=[]
    for label in labels:
        row=lookup[label['packet_id']]
        try:
            predicted=parse_entities(row['raw'])
            gold=[ENTITY_ALIASES.get(t,t) for t in label['targets']]
            entities=set(predicted)==set(gold)
            route=agent_route(label['instruction'],predicted,label['supported_categories'])
            valid=True
        except (ValueError,TypeError,KeyError):
            predicted=None
            entities=valid=False
            route=None
        details.append(dict(packet_id=label['packet_id'],phase=label['phase'],valid=valid,
                            entities_correct=entities,agent_route_correct=route==label['route'],
                            combined_correct=entities and route==label['route'],
                            predicted=predicted,route=route))
    summary={}
    for phase in ['development','screen']:
        chosen=[d for d in details if d['phase']==phase]
        selected=[lookup[d['packet_id']] for d in chosen]
        values={k:sum(d[k] for d in chosen) for k in [
            'valid','entities_correct','agent_route_correct','combined_correct']}
        times=[r['latency_s'] for r in selected]
        values.update(total=len(chosen),latency_s=dict(p50=float(np.median(times)),
                                                     p95=float(np.percentile(times,95)),
                                                     sum=sum(times)),
                      usage={k:sum(r['usage'][k] for r in selected) for k in [
                          'prompt_tokens','completion_tokens','total_tokens']})
        summary[phase]=values
    report=dict(phases=summary,requests=len(rows),usage_missing=sum(not r['usage'] for r in rows),
                non_eos_endings=[r['packet_id'] for r in rows if r['generated_ids'][-1]
                                 not in [248046,248044]],
                robot_actions=0,scope='Instruction extraction plus fixed rule routing')
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(report,indent=2))
    (args.out/'details.json').write_text(json.dumps(details,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
