ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
export CUDA_HOME=$ROOT/cuda128
export PATH=$ROOT/cuda128/bin:$PATH
export LD_LIBRARY_PATH=$ROOT/cuda128/lib:${LD_LIBRARY_PATH:-}
export PYTHONPATH=$ROOT/env/lib/python3.10/site-packages:$OUT/fast_sim_overlay_v2:/home/wangxiaoyu/rua/worker_b8/sim_deps:$OUT/fast_libero_overlay_v1/LIBERO-PRO:${PYTHONPATH:-}
rm -rf "$OUT/fast_shared_v6"
tmux kill-session -t rua-fast-shared-v6-20261212 2>/dev/null || true
tmux new-session -d -s rua-fast-shared-v6-20261212 "/mnt/conda/wangxiaoyu/rua/env/bin/python $ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py --root $ROOT --out $OUT/fast_shared_v6 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c > $OUT/fast_shared_queue_v6.log 2>&1"
echo shared_v6_started
