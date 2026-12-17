ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
ENVROOT=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
export CUDA_HOME=$ENVROOT/cuda128 PATH=$ENVROOT/cuda128/bin:$PATH
export LD_LIBRARY_PATH=$ENVROOT/cuda128/lib:${LD_LIBRARY_PATH:-}
export PYTHONPATH=$ENVROOT/env/lib/python3.10/site-packages:$OUT/fast_sim_overlay_v2:/home/wangxiaoyu/rua/worker_b8/sim_deps:$OUT/fast_libero_overlay_v1/LIBERO-PRO:${PYTHONPATH:-}
rm -rf "$OUT/fast_shared_v7"
tmux kill-session -t rua-fast-shared-v7-20261212 2>/dev/null || true
tmux new-session -d -s rua-fast-shared-v7-20261212 "/mnt/conda/wangxiaoyu/rua/env/bin/python $ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py --root $ROOT --out $OUT/fast_shared_v7 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c > $OUT/fast_shared_queue_v7.log 2>&1"
echo shared_v7_started
