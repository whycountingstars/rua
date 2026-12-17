import ast
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]


def main():
    checks={}
    out=ROOT/'runs/B8_final_validation_20261204.json'
    assert not out.exists()
    paths=list((ROOT/'deployment/worker_b').glob('b8*.py'))
    for path in paths:
        tree=ast.parse(path.read_text(encoding='utf-8'))
        if path.name=='b8_probe.py':
            strings=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant)
                     and isinstance(n.value,str) and n.value.startswith('import importlib.util')]
            assert len(strings)==1
            ast.parse(strings[0])
    checks['source_ast']=len(paths)
    docs=[ROOT/'docs/research/B/report-20261204-package8.md',
          ROOT/'deployment/worker_b/B8-README.md']
    count=0
    for path in docs:
        for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if '://' in target or target.startswith('#'):
                continue
            resolved=(path.parent/target).resolve()
            assert resolved==out.resolve() or resolved.exists(),(path,target)
            count+=1
    checks['document_links']=count
    rows=[json.loads(s) for s in (ROOT/'runs/B8_semantic_20261204_final/predictions.jsonl')
          .read_text().splitlines()]
    assert len(rows)==40
    assert all(r['generated_ids']==r['streamed_ids'] and r['usage'] for r in rows)
    assert sum(r['usage']['total_tokens'] for r in rows)==54280
    plan=json.loads((ROOT/'runs/B8_semantic_plan_20261204/plan.json').read_text())
    assert hashlib.sha256(Path(plan['source']).read_bytes()).hexdigest()==plan['source_sha256']
    checks.update(requests=40,total_tokens=54280,plan_input_sha_unchanged=True)
    run=ROOT/'runs/B8_sim_20261204_r2'
    sim=json.loads((run/'result.json').read_text())
    assert sim['status']=='passed' and sim['executed_actions']==1 and not sim['native_success']
    assert abs(sim['simulation_delta_s']-.05)<1e-9
    assert sim['graphics']['vendor']=='NVIDIA Corporation'
    for key,value in sim['images'].items():
        rgb=np.asarray(Image.open(run/(key+'.png')))
        assert list(rgb.shape)==value['shape']
        assert hashlib.sha256(rgb.tobytes()).hexdigest()==value['pixel_sha256']
    probe=json.loads((ROOT/'runs/B8_final_remote_probe_20261204.json').read_text())
    assert probe['exit']==0 and 'B8_PROCESSES []' in probe['output']
    assert 'no server running' in probe['output']
    checks.update(server_egl_render_action=True,pixel_sha_verified=2,final_remote_idle=True,
                  same_host_model_control_loop_measured=False)
    out.write_text(json.dumps(checks,indent=2))
    print(json.dumps(checks))


if __name__=='__main__':
    main()
