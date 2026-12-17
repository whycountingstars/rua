import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'external/RPent'))
from rpent.robots.components.pi05_vla_client import Pi05VLAClient  # noqa: E402
from rpent.utils.rpc.http_rpc import HttpRpcClient  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--endpoint', default='http://127.0.0.1:18927')
    parser.add_argument('--source', type=Path, default=Path('runs/vla_smoke_20261201_191806'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--requests', type=int, default=4)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    state = json.loads((args.source/'states.json').read_text())['steps'][0]['state']
    q = np.asarray(state['robot0_eef_quat'], dtype=float)
    q = q/np.linalg.norm(q)
    axisangle = q[:3]*2*np.arccos(np.clip(q[3],-1,1))/max(np.sqrt(1-q[3]**2),1e-8)
    images = {}
    provenance = {}
    for key, path in [('main_images',args.source/'agentview_policy.png/00.png'),
                      ('wrist_images',args.source/'wrist.png/00.png')]:
        images[key] = np.asarray(Image.open(path).convert('RGB'))
        provenance[key] = dict(path=str(path), shape=list(images[key].shape),
                               pixel_sha256=hashlib.sha256(images[key].tobytes()).hexdigest())
    robot_state = np.concatenate([state['robot0_eef_pos'],axisangle,state['robot0_gripper_qpos']])
    observation = dict(**images, states=robot_state.astype(np.float32),
                       task_descriptions=json.loads((args.source/'card.json').read_text())[
                           'task_language'])
    np.savez_compressed(args.out/'input_observation.npz', **images, states=observation['states'])
    rpc = HttpRpcClient(args.endpoint)
    client = Pi05VLAClient(rpc,embodiment='libero')
    health = rpc.call('healthz',timeout_s=10)
    results = []
    for index in range(args.requests):
        before = time.perf_counter()
        try:
            actions = client.predict(observation, options={'mode':'eval'})
            elapsed = time.perf_counter()-before
            assert actions.ndim == 2 and actions.shape[1] == 7
            assert np.isfinite(actions).all()
            np.save(args.out/f'actions_{index}.npy',actions,allow_pickle=False)
            results.append(dict(index=index,rpc_wall_s=elapsed,shape=list(actions.shape),
                                dtype=str(actions.dtype),finite=True,
                                minimum=actions.min(axis=0).tolist(),
                                maximum=actions.max(axis=0).tolist()))
        except Exception as exc:
            results.append(dict(index=index,error=f'{type(exc).__name__}: {exc}',
                                rpc_wall_s=time.perf_counter()-before))
            raise
        finally:
            (args.out/'requests.json').write_text(json.dumps(results,indent=2))
    (args.out/'summary.json').write_text(json.dumps(dict(
        endpoint=args.endpoint,health=health,source=str(args.source),provenance=provenance,
        state=robot_state.tolist(),requests=results,executed_actions=0,
        scope='Saved real RGB and robot state; no simulator/actions; no task-success evidence',
    ),indent=2,default=str))
    print(json.dumps(results,indent=2))


if __name__ == '__main__':
    main()
