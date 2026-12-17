ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
rm -rf "$OUT/fast_shared_v5"
tmux kill-session -t rua-fast-shared-v5-20261212 2>/dev/null || true
tmux new-session -d -s rua-fast-shared-v5-20261212 "/mnt/conda/wangxiaoyu/rua/env/bin/python $ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py --root $ROOT --out $OUT/fast_shared_v5 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c > $OUT/fast_shared_queue_v5.log 2>&1"
echo shared_v5_started
