ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
ENVROOT=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
rm -rf "$OUT/fast_shared_v11"
tmux kill-session -t rua-fast-shared-v11-20261212 2>/dev/null || true
CMD="CUDA_HOME=$ENVROOT/cuda128 PATH=$ENVROOT/cuda128/bin:\$PATH LD_LIBRARY_PATH=$ENVROOT/cuda128/lib /mnt/conda/wangxiaoyu/rua/robot_campaign_20261211/env/bin/python $ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py --root $ROOT --out $OUT/fast_shared_v11 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c"
tmux new-session -d -s rua-fast-shared-v11-20261212 "$CMD > $OUT/fast_shared_queue_v11.log 2>&1"
echo shared_v11_started
