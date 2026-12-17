set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_UUID=${1:?Pass a GPU UUID checked on this execution host}
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES="$RC_UUID" OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 MAX_JOBS=2
export PYTHONDONTWRITEBYTECODE=1
cd "$RC_CODE"
python3 - <<'PY'
import os,subprocess
uuid=os.environ['CUDA_VISIBLE_DEVICES']
row=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True).strip()
if int(row.split(',')[1])>256: raise RuntimeError('assigned_gpu_in_use')
rows=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if any(line.strip().startswith(uuid) for line in rows.splitlines()): raise RuntimeError('assigned_gpu_has_compute_process')
print('R_RUNTIME_READY',row,flush=True)
PY
for rc_seed in 100001 100002 100003; do
  "$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/R_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --operation materialize --seed "$rc_seed"
  "$RC_ENV/env/bin/python" matched_entry.py --bridge "$RC_CODE" --work-root "$RC_CODE/R_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$RC_UUID" --seed "$rc_seed"
done
