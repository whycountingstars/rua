import argparse
import hashlib
import json
from pathlib import Path


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def review(root):
    result=json.loads((root/'result.json').read_text())
    plan=json.loads((root/'plan.json').read_text())
    actions=read_rows(root/'actions.jsonl')
    calls=read_rows(root/'vla_calls.jsonl')
    decisions=read_rows(root/'decisions.jsonl')
    receipts=read_rows(root/'agent_receipts.jsonl')
    errors=[]
    if len(actions)!=result.get('env_steps'):
        errors.append('Executed action count differs from result env_steps')
    if len(calls)!=result.get('vla_calls'):
        errors.append('VLA RPC count differs from result')
    executed=sum(c['executed_actions'] for c in calls)
    vla_actions=sum(a['owner']=='vla' for a in actions)
    if executed!=vla_actions:
        errors.append('VLA executed actions differ from control ledger')
    if bool(result['environment_success']) != any(a['native_success'] for a in actions):
        errors.append('Native success differs from action ledger')
    if not isinstance(result['environment_success'],bool):
        errors.append('Nonboolean native result')
    source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (root/'source').glob('*.py')}
    if source_hashes!=plan['sources']:
        errors.append('Saved source hashes differ from plan')
    unique_receipts={r['request_id'] for r in receipts}
    if len(unique_receipts)!=len(receipts):
        errors.append('Duplicate dispatcher receipt')
    handoffs=[d for d in decisions if d['request_vla']]
    if any(d['owner']!='agent' or d.get('agent_action')!='call_vla' for d in handoffs):
        errors.append('VLA handoff not owned by agent')
    return dict(
        folder=str(root),result=result,plan_args=plan['args'],errors=errors,
        action_count=len(actions),vla_action_count=vla_actions,nonvla_actions=len(actions)-vla_actions,
        vla_rpc_count=len(calls),agent_receipts=len(receipts),handoff_requests=len(handoffs),
        request_ids=sorted(unique_receipts),
        late_discarded_actions=sum(c.get('discarded_actions',0) for c in calls),
    )


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--hybrid',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    before,after=review(args.baseline),review(args.hybrid)
    matching={
        key:before['plan_args'][key]==after['plan_args'][key]
        for key in ['suite','task','seed','max_steps','max_vla_chunks','budget_s','vla_endpoint']
    }
    matching['initial_pixels']=before['result']['initial_pixel_sha256']==after['result'][
        'initial_pixel_sha256']
    matching['initial_state']=before['result']['initial_state']==after['result']['initial_state']
    result=dict(
        baseline=before,hybrid=after,matching_conditions=matching,
        control_wall_ratio=after['result'].get('control_s',0)/before['result']['control_s'],
        both_native_success=before['result']['environment_success']
        and after['result']['environment_success'],
        model4b_gain_attributed=False,
        scope='One named development pair; separate report needed for all frozen planned pairs',
        acceptance_errors=before['errors']+after['errors'],
        note=('Failed or zero-action runs do not establish speed gain; '
              'ratio alone is not acceptance'),
    )
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ['baseline','hybrid']},indent=2))


if __name__=='__main__':
    main()
