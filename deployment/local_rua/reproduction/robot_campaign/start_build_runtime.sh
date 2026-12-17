set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
if tmux has-session -t rua-rc-build 2>/dev/null; then
  tmux kill-session -t rua-rc-build
fi
tmux new-session -d -s rua-rc-build-v2 "while [ ! -f '$RC_CODE/supplements.exit' ] || [ ! -f '$RC_CODE/runtime207.exit' ]; do sleep 3; done; export CUDA_VISIBLE_DEVICES='' CUDA_HOME='$RC_ENV/cuda128' PATH='$RC_ENV/cuda128/bin:$PATH' LD_LIBRARY_PATH='$RC_ENV/cuda128/lib' TORCH_CUDA_ARCH_LIST=8.6 MAX_JOBS=2 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1; flock '$RC_CODE/env_install.lock' '$RC_ENV/env/bin/python' -u '$RC_CODE/build_runtime.py' > '$RC_CODE/logs/build_runtime_v2.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/build_runtime_v2.exit'"
