import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

BASE=Path('/home/wangxiaoyu/rua/worker_b8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pci',required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    report=dict(status='starting',scope='One server simulation preflight, not benchmark success',
                requested_actions=1,model_requests=0)
    env=None
    try:
        sys.path.insert(0,str(BASE))
        from b4_cuda import pci_bus_id

        actual=pci_bus_id()
        assert actual.split(':')[1].lower()==args.pci.lower()
        report.update(pci=actual,cuda_visible_devices=os.environ.get('CUDA_VISIBLE_DEVICES'),
                      mujoco_gl=os.environ.get('MUJOCO_GL'))
        import numpy as np
        import yaml
        from PIL import Image

        source=BASE/'LIBERO-PRO'
        config=args.out/'libero_config'
        config.mkdir()
        package=source/'liberopro/liberopro'
        values=dict(benchmark_root=str(package),assets=str(package/'assets'),
                    bddl_files=str(package/'bddl_files'),init_states=str(package/'init_files'),
                    datasets=str(BASE/'datasets'))
        (config/'config.yaml').write_text(yaml.safe_dump(values))
        os.environ['LIBERO_CONFIG_PATH']=str(config)
        sys.path.insert(0,str(source))
        from liberopro.liberopro import benchmark
        from liberopro.liberopro.envs import OffScreenRenderEnv

        suite=benchmark.get_benchmark('libero_object_swap')()
        task=suite.get_task(0)
        before=time.perf_counter()
        env=OffScreenRenderEnv(bddl_file_name=suite.get_task_bddl_file_path(0),
                               camera_heights=256,camera_widths=256,camera_depths=True,
                               horizon=40,ignore_done=True)
        env.seed(0)
        env.reset()
        states=suite.get_task_init_states(0)
        obs=env.set_init_state(states[0])
        reset_done=time.perf_counter()
        initial={}
        for key in ['agentview_image','robot0_eye_in_hand_image']:
            rgb=np.ascontiguousarray(obs[key][::-1])
            assert rgb.shape==(256,256,3) and rgb.dtype==np.uint8
            assert rgb.std()>1
            Image.fromarray(rgb).save(args.out/(key+'.png'))
            initial[key]=dict(shape=list(rgb.shape),pixel_sha256=hashlib.sha256(
                rgb.tobytes()).hexdigest(),std=float(rgb.std()))
        from OpenGL import GL

        graphics={name:GL.glGetString(code).decode() for name,code in [
            ('vendor',GL.GL_VENDOR),('renderer',GL.GL_RENDERER),('version',GL.GL_VERSION)]}
        depth={key:dict(shape=list(np.asarray(obs[key]).shape),
                        finite=bool(np.isfinite(obs[key]).all()))
               for key in ['agentview_depth','robot0_eye_in_hand_depth']}
        assert all(value['finite'] for value in depth.values())
        action=np.array([.05,0,0,0,0,0,-1],dtype=np.float32)
        pos=np.asarray(obs['robot0_eef_pos']).copy()
        sim_before=float(env.sim.data.time)
        started=time.perf_counter()
        obs,reward,done,info=env.step(action)
        action_done=time.perf_counter()
        report.update(status='passed',suite='libero_object_swap',task=0,seed=0,
                      instruction=task.language,reset_s=reset_done-before,
                      one_action_s=action_done-started,executed_actions=1,
                      action=action.tolist(),eef_before=pos.tolist(),
                      eef_after=np.asarray(obs['robot0_eef_pos']).tolist(),images=initial,
                      native_success=bool(env.check_success()),
                      simulation_time_s=float(env.sim.data.time),
                      simulation_time_before_s=sim_before,
                      simulation_delta_s=float(env.sim.data.time)-sim_before,
                      graphics=graphics,depth=depth,
                      renderer='MuJoCo configured EGL; actual render verified nonconstant RGB')
        print('B8_SERVER_SIM_PASSED',flush=True)
    except Exception as exc:
        report.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        (args.out/'result.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report),flush=True)
        if env:
            env.close()


if __name__=='__main__':
    main()
