set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_UUID=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES="$RC_UUID" OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 MAX_JOBS=2 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
cd "$RC_CODE"
python3 - <<'PY'
import os,subprocess
uuid=os.environ['CUDA_VISIBLE_DEVICES']
row=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True).strip()
if int(row.split(',')[1])>256: raise RuntimeError('assigned_gpu_in_use')
rows=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if any(line.strip().startswith(uuid) for line in rows.splitlines()): raise RuntimeError('assigned_gpu_has_compute_process')
print('PAIRED_RUNTIME_READY',row,flush=True)
PY
"$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/F_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation materialize --seed 100003
if [ -f "$RC_CODE/F_pilot/campaign/splits/100003.json" ]; then
  "$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/F_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation episode --seed 100003
fi
for rc_seed in 100001 100003; do
  if [ ! -f "$RC_CODE/F_pilot/campaign/splits/$rc_seed.json" ]; then continue; fi
  "$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/R_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation materialize --seed "$rc_seed"
  if [ ! -f "$RC_CODE/R_pilot/campaign/splits/$rc_seed.json" ]; then continue; fi
  python3 - "$rc_seed" <<'PY'
import pathlib,json,sys
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
seed=sys.argv[1]
f=json.loads((r/'F_pilot/campaign/splits'/(seed+'.json')).read_bytes())
c=json.loads((r/'R_pilot/campaign/splits'/(seed+'.json')).read_bytes())
assert f['layout_sha256']==c['layout_sha256'],'paired_initial_layout_mismatch'
print('PAIRED_LAYOUT_MATCH',seed,f['layout_sha256'],flush=True)
PY
  "$RC_ENV/env/bin/python" matched_entry.py --bridge "$RC_CODE" --work-root "$RC_CODE/R_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --seed "$rc_seed"
done
