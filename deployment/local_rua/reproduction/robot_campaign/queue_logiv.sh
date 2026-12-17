set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
export RUA_LOCAL_RELAY=local-loopback-only RUA_LOCAL_RELAY_URL=http://127.0.0.1:19312/v1
cd "$RC_CODE"
tmux new-session -d -s rua-logiv-run-20261212 "while [ ! -f '$RC_CODE/overnight_20261212/resident_v1.exit' ]; do sleep 10; done; while [ ! -f '$RC_CODE/overnight_20261212/logiv_build_v1.exit' ]; do sleep 10; done; '$RC_ENV/env/bin/python' '$RC_CODE/run_logiv_prepared.py' > '$RC_CODE/overnight_20261212/logiv_run_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/logiv_run_v1.exit'"
tmux list-sessions
