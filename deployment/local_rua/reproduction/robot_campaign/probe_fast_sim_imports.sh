set -u
export CUDA_VISIBLE_DEVICES=""
export PYTHONPATH=/home/wangxiaoyu/rua/worker_b8/sim_deps:/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO
export LIBERO_CONFIG_PATH=/home/wangxiaoyu/rua/worker_b8/B8_sim_20261204_r2/output/libero_config
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import hashlib,importlib,json,pathlib,sys
report={'python':sys.version,'imports':{},'scope':'CPU_imports_only_no_scene_no_GPU_no_model'}
for name in ['numpy','gym','mujoco','robosuite','bddl','easydict','OpenGL','numba','h5py','liberopro.liberopro']:
 try:
  m=importlib.import_module(name)
  report['imports'][name]={'file':m.__file__,'version':getattr(m,'__version__',None)}
 except Exception as e:report['imports'][name]={'error_type':type(e).__name__,'error':str(e)}
source=pathlib.Path('/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO')
manifest=pathlib.Path('/home/wangxiaoyu/rua/worker_b8/files.json')
if manifest.is_file():
 rows=json.loads(manifest.read_bytes());bad=[]
 for item in rows:
  p=source/item['name']
  if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:bad.append(item['name'])
 report['source_manifest']={'files':len(rows),'mismatches':bad}
out=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_sim_imports_v1.json')
out.write_text(json.dumps(report,indent=2))
print(json.dumps(report))
PY
