set -u
ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
while [ ! -f "$OUT/fast_original_policy_v4/finished.json" ]; do sleep 10; done
exec /mnt/conda/wangxiaoyu/rua/env/bin/python "$ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py" --root "$ROOT" --out "$OUT/fast_shared_v4" --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c
