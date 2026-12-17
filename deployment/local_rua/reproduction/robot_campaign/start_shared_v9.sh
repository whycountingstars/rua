ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
ENVROOT=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
DEPS=$OUT/fast_robot_deps
mkdir -p "$DEPS"
for name in curobo sapien sapien.libs mplib open3d toppra yourdfpy urchin; do
  src=$ENVROOT/env/lib/python3.10/site-packages/$name
  if [ -e "$src" ] && [ ! -e "$DEPS/$name" ]; then ln -s "$src" "$DEPS/$name"; fi
done
rm -rf "$OUT/fast_shared_v9"
tmux kill-session -t rua-fast-shared-v9-20261212 2>/dev/null || true
CMD="CUDA_HOME=$ENVROOT/cuda128 PATH=$ENVROOT/cuda128/bin:\$PATH LD_LIBRARY_PATH=$ENVROOT/cuda128/lib PYTHONPATH=$DEPS:$OUT/fast_sim_overlay_v2:/home/wangxiaoyu/rua/worker_b8/sim_deps:$OUT/fast_libero_overlay_v1/LIBERO-PRO /mnt/conda/wangxiaoyu/rua/env/bin/python $ROOT/fast_recovery_delivery_v2/fast_shared_experiment_v4.py --root $ROOT --out $OUT/fast_shared_v9 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c"
tmux new-session -d -s rua-fast-shared-v9-20261212 "$CMD > $OUT/fast_shared_queue_v9.log 2>&1"
echo shared_v9_started
