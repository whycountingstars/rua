import argparse
import ast
import hashlib
import json
from pathlib import Path

from b7_pair_review import review


def renamed_ast(path):
    class Rename(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id=='l':
                node.id='local_prediction'
            return node
    return ast.dump(Rename().visit(ast.parse(path.read_text(encoding='utf-8'))))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    complete=json.loads((args.run/'complete.json').read_text())
    plan_path=args.run/'plan.json'
    plan=json.loads(plan_path.read_text())
    assert complete['complete'] and complete['episodes']==len(plan['jobs'])==4
    names=[f"{j['mode']}_t{j['task']}_s0" for j in plan['jobs']]
    episodes=json.loads((args.run/'episodes.json').read_text())
    assert len(episodes)==4
    reports={name:review(args.run/name) for name in names}
    errors=[]
    source_deviations=[]
    reference=args.run/names[0]/'source'
    required_control={
        'run_episode.py','routing.py','simulation.py','execution.py',
        'onnx_locator.py','agent_tools.py','occlusion.py',
    }
    for name,report in reports.items():
        errors.extend(f'{name}: {e}' for e in report['errors'])
        frozen=json.loads((args.run/name/'plan.json').read_text())
        for source,digest in plan['sources'].items():
            if frozen['sources'].get(source)==digest:
                continue
            old,new=reference/source,args.run/name/'source'/source
            same_ast=old.exists() and new.exists() and ast.dump(
                ast.parse(old.read_text(encoding='utf-8'))
            )==ast.dump(ast.parse(new.read_text(encoding='utf-8')))
            alpha_equivalent=(source=='benchmark_locator.py' and old.exists() and new.exists()
                              and renamed_ast(old)==renamed_ast(new))
            source_deviations.append(dict(
                episode=name,source=source,ast_equivalent=bool(same_ast),
                local_variable_rename_equivalent=alpha_equivalent,
                original_sha256=digest,episode_sha256=frozen['sources'].get(source),
            ))
            if source in required_control or not (same_ast or alpha_equivalent):
                errors.append(name+': changed executable/control source '+source)
        for local,master in [('seed','seed'),('suite','suite'),('max_steps','max_steps'),
                             ('max_vla_chunks','max_vla_chunks'),('budget_s','budget_s'),
                             ('vla_endpoint','endpoint')]:
            if frozen['args'][local]!=plan[master]:
                errors.append(name+': mismatched '+local)
    pairs=[]
    for task in sorted({j['task'] for j in plan['jobs']}):
        baseline=reports[f'vla_only_t{task}_s0']
        hybrid=reports[f'hybrid_t{task}_s0']
        before,after=baseline['result'],hybrid['result']
        same=(before['initial_pixel_sha256']==after['initial_pixel_sha256']
              and before['initial_state']==after['initial_state'])
        if not same:
            errors.append(f'task{task}: unequal initial observation')
        both_success=before['environment_success'] and after['environment_success']
        pairs.append(dict(
            task=task,same_initial_pixels_state=same,
            baseline_success=before['environment_success'],hybrid_success=after['environment_success'],
            baseline_actions=baseline['action_count'],hybrid_actions=hybrid['action_count'],
            hybrid_perception_actions=hybrid['nonvla_actions'],
            baseline_rpc=baseline['vla_rpc_count'],hybrid_rpc=hybrid['vla_rpc_count'],
            baseline_control_s=before['control_s'],hybrid_control_s=after['control_s'],
            both_success=both_success,
            successful_pair_ratio=after['control_s']/before['control_s'] if both_success else None,
            hybrid_handoff_requests=hybrid['handoff_requests'],
        ))
    successes={mode:sum(r['result']['environment_success'] for r in reports.values()
                       if r['result']['mode']==mode) for mode in ['hybrid','vla_only']}
    successful=[p for p in pairs if p['both_success']]
    ratio=(sum(p['hybrid_control_s'] for p in successful)
           /sum(p['baseline_control_s'] for p in successful)) if successful else None
    result=dict(
        pair_plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        errors=errors,episodes=reports,pairs=pairs,successes=successes,
        source_byte_deviations=source_deviations,
        successful_pairs=len(successful),successful_control_wall_ratio=ratio,
        all_planned_episodes_completed=True,
        no_fewer_successes=successes['hybrid']>=successes['vla_only'],
        strict_0p1_demonstrated=(not errors and len(successful)==2 and ratio<=.1
                                  and successes['hybrid']>=successes['vla_only']),
        fixed_development_pair_only=True,model4b_used=False,
        limitations=[
            'Two old development tasks; stochastic model output, time-varying network',
            'Control wall excludes reset/load/health; not full deployment cold-start time',
            'Perception/routing/control/transport combination, not a 4B causal effect',
            'All failures retained; speed ratio limited to both-successful pairs',
        ],
    )
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='episodes'},indent=2))


if __name__=='__main__':
    main()
