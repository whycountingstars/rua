set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
tmux new-session -d -s rua-resident-20261212 "while [ ! -f '$RC_CODE/overnight_20261212/baseline_v1/runner_finished.json' ]; do if [ -f '$RC_CODE/overnight_20261212/baseline_v1/resource_stop.json' ]; then exit 1; fi; sleep 10; done; '$RC_ENV/env/bin/python' '$RC_CODE/resident_experiment.py' --root '$RC_CODE' --baseline '$RC_CODE/overnight_20261212/baseline_v1' --out '$RC_CODE/overnight_20261212/resident_v1' --uuid '$CUDA_VISIBLE_DEVICES' > '$RC_CODE/overnight_20261212/resident_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/resident_v1.exit'"
tmux list-sessions
