set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_UUID=${1:?Pass a GPU UUID checked on this execution host}
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES="$RC_UUID" OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 MAX_JOBS=2
export PYTHONDONTWRITEBYTECODE=1
cd "$RC_CODE"
"$RC_ENV/env/bin/python" - <<'PY'
import importlib, json, os, pathlib, subprocess
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
gpu=subprocess.check_output(['nvidia-smi','-i',os.environ['CUDA_VISIBLE_DEVICES'],
    '--query-gpu=uuid,memory.used,memory.total','--format=csv,noheader,nounits'],text=True).strip()
if int(gpu.split(',')[1]) > 256:
    raise RuntimeError('assigned_gpu_in_use_do_not_launch')
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name',
    '--format=csv,noheader'],text=True)
if any(row.strip().startswith(os.environ['CUDA_VISIBLE_DEVICES']) for row in processes.splitlines()):
    raise RuntimeError('assigned_gpu_has_compute_process_do_not_launch')
for name in ['torch','sapien','mplib','curobo','clip','open3d','toppra']:
    importlib.import_module(name)
for name in ['objects.zip','embodiments.zip','ViT-B-32.pt']:
    receipt=json.loads((root/'downloads'/(name+'.verified.json')).read_bytes())
    if receipt.get('verified') is not True:
        raise RuntimeError('asset_not_verified:'+name)
print('RUNTIME_READY',gpu,flush=True)
PY
for rc_seed in 100001 100002 100003; do
  "$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/F_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation materialize --seed "$rc_seed"
  "$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/F_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation episode --seed "$rc_seed"
done
