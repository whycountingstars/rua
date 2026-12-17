#!/usr/bin/env bash
set -euo pipefail
RC_OUT=/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212
export PYTHONPATH="$RC_OUT/fast_sim_overlay_v2:/home/wangxiaoyu/rua/worker_b8/sim_deps:$RC_OUT/fast_libero_overlay_v1/LIBERO-PRO:${PYTHONPATH:-}"
export LIBERO_CONFIG_PATH="$RC_OUT/fast_libero_overlay_v1/libero_config"
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
exec /mnt/conda/wangxiaoyu/rua/env/bin/python "$@"
