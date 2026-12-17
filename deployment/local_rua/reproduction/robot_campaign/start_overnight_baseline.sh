set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT=$RC_CODE/overnight_20261212/baseline_v1
RC_UUID=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export CUDA_VISIBLE_DEVICES="$RC_UUID" OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 MAX_JOBS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
mkdir -p overnight_20261212
tmux new-session -d -s rua-overnight-20261212 "'$RC_ENV/env/bin/python' '$RC_CODE/overnight_baseline.py' --root '$RC_CODE' --out '$RC_OUT' --uuid '$RC_UUID' > '$RC_CODE/overnight_20261212/baseline_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/baseline_v1.exit'"
tmux list-sessions
