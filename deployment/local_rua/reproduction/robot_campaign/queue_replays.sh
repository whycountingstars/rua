set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
cat > "$RC_CODE/run_replays.sh" <<'SH'
set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
while [ ! -f "$RC_CODE/continue_pairs.exit" ]; do sleep 3; done
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
python3 - <<'PY'
import os,subprocess
uuid=os.environ['CUDA_VISIBLE_DEVICES']
row=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True).strip()
if int(row.split(',')[1])>256: raise RuntimeError('assigned_gpu_in_use')
print('REPLAY_RUNTIME_READY',row,flush=True)
PY
for branch in F R; do
  for seed in 100001 100003; do
    eid="${branch}__fallback__reproduction__${seed}__a1"
    if [ ! -f "$RC_CODE/${branch}_pilot/campaign/evidence/$eid/episode.json" ]; then continue; fi
    "$RC_ENV/env/bin/python" "$RC_CODE/record_replay.py" --work-root "$RC_CODE/${branch}_pilot" --episode-id "$eid" --out "$RC_CODE/replays_v1/$eid"
  done
done
SH
tmux new-session -d -s rua-rc-replays "bash '$RC_CODE/run_replays.sh' > '$RC_CODE/logs/replays_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/replays_v1.exit'"
