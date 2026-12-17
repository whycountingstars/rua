import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deployment/hybrid'))
from agent_tools import AgentVlaDispatcher  # noqa: E402
from routing import HandoffRouter, Observation  # noqa: E402


def observe(frame, now, **options):
    return Observation(
        episode_id='B_review',target_id='can_1',frame_id=frame,
        captured_s=now,now_s=now,eef_world_m=options.pop('eef',(.4,0,.2)),
        surface_world_m=options.pop('point',(0,0,0)),
        visible=options.pop('visible',True),confidence=.9,unique_category=True,
        **options,
    )


def main():
    out=ROOT/'runs/B7_router_review_20261204'
    out.mkdir(exist_ok=False)
    results={}
    for name, eef, overlap, evidence in [
        ('far_occluded',(.4,0,.2),True,'kinematic_projection_overlap'),
        ('near_without_evidence',(0,0,.1),False,'none'),
        ('near_supported_overlap',(0,0,.1),True,'kinematic_projection_overlap'),
    ]:
        router=HandoffRouter('B_review','can_1')
        router.update(observe(0,1))
        router.update(observe(1,1.1))
        decision=router.update(observe(2,1.2,eef=eef,visible=False,point=None,
                                      arm_overlap=overlap,occlusion_evidence=evidence))
        assert decision['request_vla'] == (name=='near_supported_overlap')
        results[name]=decision
    router=HandoffRouter('B_review','can_1')
    router.update(observe(0,1,eef=(0,0,.1)))
    decision=router.update(observe(1,1.1,eef=(0,0,.1)))
    calls=[]
    dispatcher=AgentVlaDispatcher(lambda d:calls.append(d['request_id']) or {'chunks':1},
                                  lambda:False,clock=lambda:1.2)
    first=dispatcher.handle(decision,router)
    duplicate=dispatcher.handle(decision,router)
    assert len(calls)==1 and duplicate['duplicate'] and router.stage=='REACQUIRE'
    assert not first['native_success']
    results['duplicate_dispatch']=dict(first=first,duplicate=duplicate,actual_calls=len(calls))
    (out/'summary.json').write_text(json.dumps(dict(
        cases=results,synthetic_only=True,model_calls=0,executed_actions=0,
        conclusion=('Far loss and missing overlap evidence reject; supported near handoff '
                    'is only a request, not grasp success'),
    ),indent=2))
    print('B7_ROUTER_REVIEW_PASSED',out)


if __name__=='__main__':
    main()
