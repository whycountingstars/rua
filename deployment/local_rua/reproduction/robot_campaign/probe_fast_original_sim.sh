set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT=$RC_CODE/overnight_20261212
RC_UUID=GPU-b258a8a5-6a34-8eaf-a019-ffc72a6a5068
python3 - "$RC_UUID" <<'PY'
import json,subprocess,sys
u=sys.argv[1]
r=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.used','--format=csv,noheader,nounits'],text=True)
rows=[x.split(',') for x in r.splitlines()]
selected=[x for x in rows if x[1].strip()==u]
p=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if len(selected)!=1 or int(selected[0][2])>256 or any(x.startswith(u) for x in p.splitlines()):raise RuntimeError('assigned_probe_device_not_free')
print(json.dumps({'selected':selected[0],'compute':p}))
PY
export PYTHONPATH="$RC_OUT/fast_official_source/harness/src:/home/wangxiaoyu/rua/worker_b8/sim_deps:/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO"
export LIBERO_CONFIG_PATH=/home/wangxiaoyu/rua/worker_b8/B8_sim_20261204_r2/output/libero_config
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
export RUA_PROBE_GPU_UUID="$RC_UUID"
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import hashlib,json,os,pathlib,subprocess,time
out=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_original_sim_probe_v1')
out.mkdir(exist_ok=False)
started=time.perf_counter();sim=None
report={'scope':'original_Fast_harness_LIBERO_sim_only_no_model_no_policy_score','status':'started'}
try:
 from rua_harness.benches import egl
 selected=[i for i,row in egl.gpus().items() if row['uuid']==os.environ['RUA_PROBE_GPU_UUID'].removeprefix('GPU-')]
 if len(selected)!=1:raise ValueError('exact_probe_GPU_not_resolved')
 report.update(smi_gpu_index=selected[0],egl_device=egl.pin(selected[0]))
 from rua_harness.benches.libero.sim import LiberoSim
 import numpy as np
 from PIL import Image
 sim=LiberoSim('libero_spatial_t0',size=512)
 report['reset_facts']=sim.reset(0)
 for cam in ['agentview','wrist']:
  picture=sim.picture(cam)
  report[cam+'_keys']=list(picture)
  for key,value in picture.items():
   if isinstance(value,np.ndarray):
    report[cam+'_'+key]={'shape':list(value.shape),'dtype':str(value.dtype),'finite':bool(np.isfinite(value).all()),'sha256':hashlib.sha256(value.tobytes()).hexdigest()}
    if value.dtype==np.uint8 and value.ndim==3:Image.fromarray(value).save(out/(cam+'_'+key+'.png'))
 report['status_before_step']=sim.status()
 sim.step(np.array([0,0,0,0,0,0,-1],dtype=np.float32))
 report['status_after_step']=sim.status()
 report['status']='passed'
except Exception as e:
 report.update(status='failed',error_type=type(e).__name__,error=str(e))
finally:
 if sim is not None:sim.close()
 report['elapsed_seconds']=time.perf_counter()-started
 (out/'review.json').write_text(json.dumps(report,indent=2,default=lambda x:x.tolist() if hasattr(x,'tolist') else str(x)))
 print(json.dumps(report,default=lambda x:x.tolist() if hasattr(x,'tolist') else str(x)))
PY
