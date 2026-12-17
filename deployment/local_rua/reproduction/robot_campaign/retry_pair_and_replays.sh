set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
python3 - <<'PY'
import os,subprocess
uuid=os.environ['CUDA_VISIBLE_DEVICES']
row=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True).strip()
if int(row.split(',')[1])>256: raise RuntimeError('assigned_gpu_in_use')
print('RETRY_RUNTIME_READY',row,flush=True)
PY
"$RC_ENV/env/bin/python" retry_matched.py --bridge "$RC_CODE" --work-root "$RC_CODE/R_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid "$CUDA_VISIBLE_DEVICES" --seed 100003
for eid in F__fallback__reproduction__100001__a1 F__fallback__reproduction__100003__a1 R__fallback__reproduction__100001__a1 R__fallback__reproduction__100003__a2; do
  branch=${eid:0:1}
  "$RC_ENV/env/bin/python" record_replay.py --work-root "$RC_CODE/${branch}_pilot" --episode-id "$eid" --out "$RC_CODE/replays_v2/$eid"
done
